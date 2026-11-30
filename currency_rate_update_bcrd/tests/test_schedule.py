# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 8-12 of specs/currency_rate_update_bcrd.md ("Provisional
dates and the schedule")."""

from datetime import date
from unittest import mock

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


@tagged("post_install", "-at_install")
class TestSchedule(BcrdCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider.write(
            {"next_run": date(2026, 11, 6), "last_successful_run": False}
        )

    def serve_until(self, day):
        self.serve(
            usd=usd_workbook(cut_after(U1_ROWS, day)),
            other=other_workbook(cut_after(O1_ROWS, day)),
        )

    def scheduled_update(self, when):
        with freeze_time(when):
            self.Provider._scheduled_update()

    def step_08(self):
        self.serve_until(6)
        self.scheduled_update("2026-11-07 00:01:00")

    def step_09(self):
        self.step_08()
        self.scheduled_update("2026-11-08 00:01:00")
        self.scheduled_update("2026-11-10 00:01:00")

    def step_10(self):
        self.serve_until(10)
        self.scheduled_update("2026-11-11 00:01:00")

    def test_08_friday_evening(self):
        """R25, R27.2, R37 (test 8): Friday's run stores Thursday's rate on
        Friday and Friday's rate on Monday, provisionally."""
        self.step_08()
        self.assertRates(self.usd, {date(2026, 11, 6): 58.1, date(2026, 11, 9): 58.2})
        self.assertRates(self.eur, {date(2026, 11, 6): 67.1, date(2026, 11, 9): 67.2})
        self.assertEqual(self.provider.last_successful_run, date(2026, 11, 9))

    def test_09_weekend(self):
        """R34 (test 9): runs with nothing new change nothing and post
        nothing."""
        self.step_08()
        messages = self.provider.message_ids
        self.scheduled_update("2026-11-08 00:01:00")
        self.scheduled_update("2026-11-10 00:01:00")
        self.assertRates(self.usd, {date(2026, 11, 6): 58.1, date(2026, 11, 9): 58.2})
        self.assertEqual(self.provider.message_ids, messages)
        self.assertEqual(self.provider.last_successful_run, date(2026, 11, 9))

    def test_10_holiday_moves_provisional_rate(self):
        """R26 (test 10): Monday was a holiday, so Friday's rate moves to
        Tuesday and the Monday record is removed."""
        self.step_09()
        self.step_10()
        self.assertRates(
            self.usd,
            {
                date(2026, 11, 6): 58.1,
                date(2026, 11, 10): 58.2,
                date(2026, 11, 11): 58.3,
            },
        )
        self.assertRates(
            self.eur,
            {
                date(2026, 11, 6): 67.1,
                date(2026, 11, 10): 67.2,
                date(2026, 11, 11): 67.3,
            },
        )
        self.assertConverts(100.0, self.usd, date(2026, 11, 9), 5810.0)
        self.assertEqual(self.provider.last_successful_run, date(2026, 11, 11))

    def test_11_edited_record_is_kept(self):
        """R26 (test 11): a provisional record the user edited is no longer the
        provider's, so it is kept; the EUR one is removed."""
        self.step_09()
        edited = self.record(self.usd, date(2026, 11, 9))
        edited.inverse_company_rate = 58.25
        self.assertFalse(edited.provider_id)
        self.step_10()
        self.assertTrue(edited.exists())
        self.assertAlmostEqual(edited.inverse_company_rate, 58.25, places=9)
        self.assertFalse(self.record(self.eur, date(2026, 11, 9)))

    def test_cleanup_scope(self):
        """R26, R58: the clean-up touches only the provider's company and
        currencies, and only dates before the newest market date."""
        self.step_09()
        # Its own provider does not run here (no automatic updates).
        other_company = self.env["res.company"].create(
            {
                "name": "Otra Ficticia SRL",
                "currency_id": self.dop.id,
                "currency_rates_autoupdate": False,
            }
        )
        other_provider = self.Provider.create(
            {
                "service": "bcrd",
                "company_id": other_company.id,
                "currency_ids": [Command.set(self.usd.ids)],
                "next_run": date(2026, 11, 6),
            }
        )
        foreign = self.Rate.create(
            {
                "company_id": other_company.id,
                "currency_id": self.usd.id,
                "name": date(2026, 11, 9),
                "rate": 1 / 58.2,
                "provider_id": other_provider.id,
            }
        )
        self.provider.currency_ids = self.usd
        self.step_10()
        self.assertTrue(foreign.exists())
        # EUR is no longer among the provider's currencies: its record stays.
        self.assertTrue(self.record(self.eur, date(2026, 11, 9)))
        self.assertFalse(self.record(self.usd, date(2026, 11, 9)))

    def test_market_rule_keeps_records(self):
        """R26: the clean-up runs only under "day it is used"."""
        self.provider.bcrd_date_rule = "market"
        stray = self.Rate.create(
            {
                "company_id": self.company.id,
                "currency_id": self.usd.id,
                "name": date(2026, 11, 9),
                "rate": 1 / 58.2,
                "provider_id": self.provider.id,
            }
        )
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        self.assertTrue(stray.exists())

    def test_12_morning_retry(self):
        """R38 (test 12): the morning retry runs BCRD providers only, with
        OCA's selection, and a second run changes nothing."""
        cron = self.env.ref("currency_rate_update_bcrd.ir_cron_bcrd_morning_retry")
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "days"))
        self.assertEqual(
            (cron.nextcall.hour, cron.nextcall.minute), (10, 30), "10:30 UTC"
        )
        self.assertEqual(cron.model_id.model, "res.currency.rate.provider")

        ecb_company = self.env["res.company"].create(
            {
                "name": "Euro Ficticio SL",
                "currency_id": self.eur.id,
                "currency_rates_autoupdate": True,
            }
        )
        ecb = self.Provider.create(
            {
                "service": "ECB",
                "company_id": ecb_company.id,
                "currency_ids": [Command.set(self.usd.ids)],
                "next_run": date(2026, 11, 6),
            }
        )
        Provider = type(self.Provider)
        original = Provider._obtain_rates
        ecb_calls = []

        def obtain(provider, *args):
            if provider.service == "ECB":
                ecb_calls.append(provider)
                return {}
            return original(provider, *args)

        self.serve_until(6)
        with mock.patch.object(
            Provider, "_obtain_rates", autospec=True, side_effect=obtain
        ):
            with freeze_time("2026-11-07 10:30:00"):
                cron.ir_actions_server_id.run()
            self.assertFalse(ecb_calls)
            self.assertRates(
                self.usd, {date(2026, 11, 6): 58.1, date(2026, 11, 9): 58.2}
            )
            self.assertEqual(self.provider.last_successful_run, date(2026, 11, 9))
            with freeze_time("2026-11-07 10:30:00"):
                cron.ir_actions_server_id.run()
            self.assertFalse(ecb_calls)
            self.assertRates(
                self.usd, {date(2026, 11, 6): 58.1, date(2026, 11, 9): 58.2}
            )
            # OCA's own daily run still picks every provider.
            with freeze_time("2026-11-07 10:30:00"):
                self.Provider._scheduled_update()
            self.assertEqual(ecb_calls, [ecb])
