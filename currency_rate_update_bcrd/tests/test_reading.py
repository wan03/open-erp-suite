# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 1-7 of specs/currency_rate_update_bcrd.md ("Reading and
dates"), and the requirements they lean on."""

from datetime import date

from odoo import Command
from odoo.tests import freeze_time, tagged

from .common import (
    O1_ROWS,
    U1_ROWS,
    BcrdCommon,
    cut_after,
    other_workbook,
    usd_workbook,
)

LOGGER = "odoo.addons.currency_rate_update_bcrd.models.res_currency_rate_provider"


@tagged("post_install", "-at_install")
class TestReading(BcrdCommon):
    def test_01_day_it_is_used(self):
        """R24.1, R27.2, R28, R31, R59 (test 1): each rate is stored on the next
        market day, the newest one on the next weekday (provisional)."""
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        self.assertRates(
            self.usd,
            {
                date(2026, 11, 6): 58.1,
                date(2026, 11, 10): 58.2,
                date(2026, 11, 11): 58.3,
                date(2026, 11, 12): 58.4,
            },
        )
        self.assertRates(
            self.eur,
            {
                date(2026, 11, 6): 67.1,
                date(2026, 11, 10): 67.2,
                date(2026, 11, 11): 67.3,
                date(2026, 11, 12): 67.4,
            },
        )
        # R59: 100.00 USD at 58.1 is 5,810.00 DOP; the holiday carries 11-06.
        self.assertConverts(100.0, self.usd, date(2026, 11, 9), 5810.0)
        self.assertConverts(100.0, self.usd, date(2026, 11, 10), 5820.0)
        # The spec writes 16,800.00 here, but that is 250 x 67.2, the rate of
        # 11-10; by the spec's own rates 11-07 carries 11-06's 67.1 (question
        # in the PR). 250 x 67.1 = 16,775.00.
        self.assertConverts(250.0, self.eur, date(2026, 11, 7), 16775.0)
        self.assertConverts(250.0, self.eur, date(2026, 11, 10), 16800.0)
        records = self.Rate.search([("company_id", "=", self.company.id)])
        self.assertEqual(records.provider_id, self.provider)
        self.assertFalse(self.failure_messages())

    def test_02_market_date(self):
        """R24.2, R27.1 (test 2): under "BCRD market date" each rate is stored
        on its market date, and nothing on the next weekday."""
        self.provider.bcrd_date_rule = "market"
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        self.assertRates(
            self.usd,
            {
                date(2026, 11, 5): 58.1,
                date(2026, 11, 6): 58.2,
                date(2026, 11, 10): 58.3,
                date(2026, 11, 11): 58.4,
            },
        )
        self.assertConverts(100.0, self.usd, date(2026, 11, 9), 5820.0)

    def test_03_usd_sell(self):
        """R29 (test 3): "Sell" takes BCRD's Venta column for USD only."""
        self.provider.bcrd_date_rule = "market"
        self.provider.bcrd_usd_side = "sell"
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        usd = self.rates(self.usd)
        self.assertAlmostEqual(usd[date(2026, 11, 5)], 58.5, places=9)
        self.assertAlmostEqual(usd[date(2026, 11, 11)], 58.8, places=9)
        self.assertRates(
            self.eur,
            {
                date(2026, 11, 5): 67.1,
                date(2026, 11, 6): 67.2,
                date(2026, 11, 10): 67.3,
                date(2026, 11, 11): 67.4,
            },
        )

    def test_04_integer_and_trailing_space(self):
        """R8, R20, R22 (test 4): an integer rate cell and a month label with a
        trailing space are read, and no skipped-rows note is posted."""
        self.provider.bcrd_date_rule = "market"
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2025, 12, 1), date(2025, 12, 31))
        self.assertRates(self.usd, {date(2025, 12, 30): 60.0, date(2025, 12, 31): 60.0})
        self.assertFalse(self.notes())
        self.assertFalse(self.failure_messages())

    def test_05_other_currencies(self):
        """R18, R21, R31, R53 (test 5): CAD and JPY come from the other workbook,
        which is the only one downloaded; the 13 currencies of R31 are offered,
        VES is not."""
        self.provider.bcrd_date_rule = "market"
        self.provider.currency_ids = self.cad | self.jpy
        self.server.log.clear()
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 5))
        self.assertRates(self.cad, {date(2026, 11, 5): 41.1})
        self.assertRates(self.jpy, {date(2026, 11, 5): 0.38})
        self.assertConverts(1000.0, self.jpy, date(2026, 11, 5), 380.0)
        self.assertEqual(self.server.paths(), ["/other"])
        expected = {
            "DOP",
            "USD",
            "EUR",
            "AUD",
            "BRL",
            "CAD",
            "CHF",
            "CNY",
            "DKK",
            "GBP",
            "JPY",
            "NOK",
            "SEK",
        }
        self.assertEqual(set(self.provider._get_supported_currencies()), expected)
        self.assertNotIn("VES", self.provider._get_supported_currencies())
        self.assertNotIn("XDR", self.provider._get_supported_currencies())
        self.assertLessEqual(
            set(self.provider.available_currency_ids.mapped("name")), expected
        )
        self.assertIn(self.jpy, self.provider.available_currency_ids)

    def test_06_company_in_dollars(self):
        """R30, R32 (test 6): a company that keeps its books in USD gets cross
        rates through DOP, its own currency is never written."""
        company = self.env["res.company"].create(
            {"name": "Zona Ficticia SRL", "currency_id": self.usd.id}
        )
        provider = self.Provider.create(
            {
                "service": "bcrd",
                "company_id": company.id,
                "currency_ids": [Command.set((self.eur | self.dop | self.usd).ids)],
                "bcrd_date_rule": "market",
            }
        )
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 5), provider)
        self.assertRates(self.eur, {date(2026, 11, 5): 1.154905335628227}, company)
        self.assertRates(self.dop, {date(2026, 11, 5): 0.01721170395869191}, company)
        self.assertFalse(self.rates(self.usd, company))
        provider.bcrd_usd_side = "sell"
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 5), provider)
        self.assertRates(self.eur, {date(2026, 11, 5): 1.147008547008547}, company)
        # R58: the first company's provider and records are untouched.
        self.assertFalse(self.rates(self.usd))

    def test_07_unsupported_company_currency(self):
        """R30, R33 (test 7): a company in MXN gets OCA's failure message, which
        names the supported company currencies, and no rate."""
        mxn = self.env.ref("base.MXN")
        mxn.active = True
        company = self.env["res.company"].create(
            {"name": "Pesos Ficticios SA", "currency_id": mxn.id}
        )
        provider = self.Provider.create(
            {
                "service": "bcrd",
                "company_id": company.id,
                "currency_ids": [Command.set(self.usd.ids)],
            }
        )
        self.server.log.clear()
        self.run_wizard_failing(date(2026, 11, 5), date(2026, 11, 6), provider)
        self.assertFalse(self.Rate.search([("company_id", "=", company.id)]))
        message = self.failure_messages(provider)
        self.assertEqual(len(message), 1)
        for name in ("MXN", "DOP", "USD", "EUR", "JPY"):
            self.assertIn(name, message.body)
        # Nothing to download for a company the provider cannot serve.
        self.assertFalse(self.server.log)

    def test_gap_rule(self):
        """R24.1: when the next market day is more than 7 days away, the rate
        goes to the next weekday (2025-12-31, a Wednesday, gives 2026-01-01)."""
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2025, 12, 25), date(2026, 1, 2))
        self.assertRates(self.usd, {date(2025, 12, 31): 60.0, date(2026, 1, 1): 60.0})

    def test_window_upper_bound(self):
        """R27.2: the next applicable rate after the window is stored only when
        it is at most 7 days after the end, and R28: nothing else is."""
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2026, 1, 2), date(2026, 10, 29))
        self.assertFalse(self.rates(self.usd))
        self.run_wizard(date(2026, 1, 2), date(2026, 10, 30))
        self.assertRates(self.usd, {date(2026, 11, 6): 58.1})

    def test_corrections(self):
        """R36: a later run over a stored date writes BCRD's corrected value."""
        self.provider.bcrd_date_rule = "market"
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 6))
        rows = [list(r) for r in U1_ROWS]
        rows[3][3] = 58.2088
        self.serve(usd=usd_workbook(rows))
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 6))
        self.assertRates(
            self.usd, {date(2026, 11, 5): 58.1, date(2026, 11, 6): 58.2088}
        )
        self.assertEqual(
            self.record(self.usd, date(2026, 11, 6)).provider_id, self.provider
        )

    def test_request_shape(self):
        """R15, R18: one plain GET per workbook and run, with the module's
        client name, no cookie and no query string."""
        self.server.log.clear()
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 6))
        self.assertEqual(sorted(self.server.paths()), ["/other", "/usd"])
        for method, path, headers in self.server.log:
            self.assertEqual(method, "GET")
            self.assertNotIn("?", path)
            self.assertEqual(
                headers.get("User-Agent"), "currency_rate_update_bcrd/19.0"
            )
            self.assertNotIn("Cookie", headers)
            self.assertNotIn("Authorization", headers)

    def test_usd_only(self):
        """R18: a DOP company asking only for USD downloads only the USD file."""
        self.provider.currency_ids = self.usd
        self.server.log.clear()
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 6))
        self.assertEqual(self.server.paths(), ["/usd"])

    def test_market_days_union(self):
        """R24.1: market days are the union of the workbooks read: a day missing
        from the other workbook still moves the USD rate, and a currency's rate
        is carried to the next market day of either file."""
        self.serve(other=other_workbook([r for r in O1_ROWS if r[2] != 10]))
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        self.assertRates(
            self.eur,
            {
                date(2026, 11, 6): 67.1,
                date(2026, 11, 10): 67.2,
                date(2026, 11, 12): 67.4,
            },
        )
        self.assertAlmostEqual(self.rates(self.usd)[date(2026, 11, 11)], 58.3, places=9)

    def test_logging(self):
        """R55: a run logs the provider, the window, the files with size and
        Last-Modified, the newest market date and the number of rates."""
        with self.assertLogs(LOGGER, level="INFO") as logs:
            self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        text = "\n".join(logs.output)
        self.assertIn("2026-11-01", text)
        self.assertIn("2026-11-11", text)
        self.assertIn(f"{len(self.server.routes['/usd'][1])} bytes", text)
        self.assertIn("Fri, 06 Nov 2026 21:15:00 GMT", text)
        self.assertIn("newest market date 2026-11-11", text)
        self.assertIn("8 rates", text)

    def test_long_interval_newest_only(self):
        """R39: a provider updated every week gets only the newest rate of the
        period (OCA's newest_only)."""
        self.provider.write(
            {
                "interval_type": "weeks",
                "next_run": date(2026, 11, 7),
                "last_successful_run": False,
                "currency_ids": [Command.set(self.usd.ids)],
            }
        )
        self.serve(
            usd=usd_workbook(cut_after(U1_ROWS, 6)),
            other=other_workbook(cut_after(O1_ROWS, 6)),
        )
        with freeze_time("2026-11-07 00:01:00"):
            self.Provider._scheduled_update()
        self.assertRates(self.usd, {date(2026, 11, 9): 58.2})
