# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""specs/contract_recurring_revenue.md section A (R1-R13), acceptance tests 1-7."""

from freezegun import freeze_time

from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged

from .common import D, RevenueDataMixin

# Acceptance test 2: (month, contract, opening, closing, kind, movement)
MAIN_ROWS = [
    ("2026-01-01", "C1", 0.0, 3000.0, "new", 3000.0),
    ("2026-01-01", "C2", 0.0, 3000.0, "new", 3000.0),
    ("2026-01-01", "C4", 0.0, 1500.0, "new", 1500.0),
    ("2026-01-01", "C5", 0.0, 1500.0, "new", 1500.0),
    ("2026-02-01", "C1", 3000.0, 3000.0, "unchanged", 0.0),
    ("2026-02-01", "C2", 3000.0, 3000.0, "unchanged", 0.0),
    ("2026-02-01", "C3", 0.0, 1500.0, "new", 1500.0),
    ("2026-02-01", "C4", 1500.0, 1200.0, "contraction", -300.0),
    ("2026-02-01", "C5", 1500.0, 0.0, "churn", -1500.0),
    ("2026-03-01", "C1", 3000.0, 3000.0, "unchanged", 0.0),
    ("2026-03-01", "C2", 3000.0, 4000.0, "expansion", 1000.0),
    ("2026-03-01", "C3", 1500.0, 1500.0, "unchanged", 0.0),
    ("2026-03-01", "C4", 1200.0, 1200.0, "unchanged", 0.0),
    ("2026-03-01", "C5", 0.0, 1500.0, "reactivation", 1500.0),
    ("2026-04-01", "C1", 3000.0, 3000.0, "unchanged", 0.0),
    ("2026-04-01", "C2", 4000.0, 4000.0, "unchanged", 0.0),
    ("2026-04-01", "C3", 1500.0, 0.0, "churn", -1500.0),
    ("2026-04-01", "C4", 1200.0, 1200.0, "unchanged", 0.0),
    ("2026-04-01", "C5", 1500.0, 1500.0, "unchanged", 0.0),
]

# Acceptance test 2, month summary: month -> (opening, new, expansion, reactivation,
# contraction, churn, currency effect, closing, ARR, active at opening, new #,
# reactivated #, churned #, active at close, gross MRR churn %, contract churn %,
# net revenue retention %); None = left empty.
MAIN_SUMMARY = {
    "2026-01-01": (
        0.0,
        9000.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        9000.0,
        108000.0,
        0,
        4,
        0,
        0,
        4,
        None,
        None,
        None,
    ),
    "2026-02-01": (
        9000.0,
        1500.0,
        0.0,
        0.0,
        -300.0,
        -1500.0,
        0.0,
        8700.0,
        104400.0,
        4,
        1,
        0,
        1,
        4,
        20.0,
        25.0,
        80.0,
    ),
    "2026-03-01": (
        8700.0,
        0.0,
        1000.0,
        1500.0,
        0.0,
        0.0,
        0.0,
        11200.0,
        134400.0,
        4,
        0,
        1,
        0,
        5,
        0.0,
        0.0,
        111.49,
    ),
    "2026-04-01": (
        11200.0,
        0.0,
        0.0,
        0.0,
        0.0,
        -1500.0,
        0.0,
        9700.0,
        116400.0,
        5,
        0,
        0,
        1,
        4,
        13.39,
        20.0,
        86.61,
    ),
}

SUMMARY_FIELDS = [
    "opening_mrr",
    "new_mrr",
    "expansion_mrr",
    "reactivation_mrr",
    "contraction_mrr",
    "churn_mrr",
    "currency_effect",
    "closing_mrr",
    "arr",
    "active_opening_count",
    "new_count",
    "reactivated_count",
    "churned_count",
    "active_closing_count",
    "gross_mrr_churn_rate",
    "contract_churn_rate",
    "net_retention_rate",
]


@tagged("post_install", "-at_install")
class TestRevenueFigures(RevenueDataMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_revenue_data()

    def _snapshot(self, rows):
        return sorted(
            (
                str(r.month),
                r.contract_id.name,
                r.opening_mrr,
                r.closing_mrr,
                r.kind,
                r.movement,
                r.opening_mrr_company,
                r.closing_mrr_company,
                r.movement_company,
                r.currency_effect,
                r.in_progress,
            )
            for r in rows
        )

    def _assert_main_rows(self):
        contracts = self.c1 | self.c2 | self.c3 | self.c4 | self.c5
        rows = self._rows()
        self.assertEqual(len(rows), 19, "Acceptance test 2: exactly 19 rows")
        self.assertEqual(rows.contract_id, contracts)
        got = sorted(
            (
                str(r.month),
                r.contract_id.name,
                r.opening_mrr,
                r.closing_mrr,
                r.kind,
                r.movement,
            )
            for r in rows
        )
        self.assertEqual(got, sorted(MAIN_ROWS))
        for row in rows:
            # Same currency: company figures equal contract figures, no effect.
            self.assertEqual(row.currency_id, self.dop)
            self.assertEqual(row.company_currency_id, self.dop)
            self.assertEqual(row.opening_mrr_company, row.opening_mrr)
            self.assertEqual(row.closing_mrr_company, row.closing_mrr)
            self.assertEqual(row.movement_company, row.movement)
            self.assertEqual(row.currency_effect, 0.0)
            self.assertEqual(row.in_progress, row.month == D("2026-04-01"))

    def _assert_summary(self, month, expected):
        line = self._summary(month)
        self.assertEqual(len(line), 1, month)
        for fname, value in zip(SUMMARY_FIELDS, expected, strict=True):
            if value is None:
                self.assertFalse(line.rates_available, month)
                self.assertFalse(line[fname], f"{month} {fname} must be empty")
            else:
                self.assertAlmostEqual(
                    line[fname], value, places=2, msg=f"{month} {fname}"
                )

    def test_01_line_mrr(self):
        """R2 (acceptance test 1): the report uses OCA's line MRR for every rule."""
        b, p, s, r = self.plan_basico, self.plan_pro, self.soporte, self.respaldo
        start = "2026-01-01"
        contract = self._contract(
            "Alfa planes",
            self.alfa,
            [
                self._line(b, start, qty=2),
                self._line(p, start, rule="yearly"),
                self._line(s, start, rule="quarterly"),
                self._line(r, start, rule="weekly"),
                self._line(b, start, interval=2),
                self._line(s, start, rule="quarterly", discount=20.0),
                self._line(b, start, rule="monthlylastday"),
            ],
        )
        self.assertEqual(
            contract.contract_line_ids.mapped("monthly_recurring"),
            [3000.0, 3000.0, 1500.0, 3000.0, 750.0, 1200.0, 1500.0],
        )
        self._compute("2026-01-31")
        row = self._row(contract, "2026-01-01")
        self.assertEqual(len(row), 1)
        self.assertEqual(row.closing_mrr, 13950.0)
        self.assertEqual(row.kind, "new")
        self.assertEqual(row.movement, 13950.0)

    def test_02_main_scenario(self):
        """R1, R3, R4, R5, R6, R7, R9, R10 (acceptance test 2): rows, kinds and the
        month summary; a second computation gives the same rows."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        self._assert_main_rows()
        for contract in self.c6 | self.c7 | self.c8:
            self.assertFalse(self._rows(contracts=contract), contract.name)
        for month, expected in MAIN_SUMMARY.items():
            self._assert_summary(month, expected)
        self.assertTrue(self._summary("2026-04-01").in_progress)
        self.assertFalse(self._summary("2026-03-01").in_progress)
        # No month after the as-of month is computed (R5).
        self.assertFalse(self._summary("2026-05-01"))
        self.assertTrue(self.company.contract_revenue_computed_at)

        before = self._snapshot(self._rows())
        self._compute("2026-04-15")
        self._assert_main_rows()
        self.assertEqual(self._snapshot(self._rows()), before)

    def test_03_currency_effect(self):
        """R8 (acceptance test 3): company-currency amounts and currency effect."""
        rates = self.env["res.currency.rate"]
        for day, rate in (
            ("2026-01-01", 60.0),
            ("2026-02-15", 62.0),
            ("2026-03-20", 61.0),
        ):
            rates.create(
                {
                    "name": D(day),
                    "currency_id": self.usd.id,
                    "company_id": self.company.id,
                    "inverse_company_rate": rate,
                }
            )
        c10 = self._contract(
            "C10",
            self.epsilon,
            [
                self._line(self.plan_basico, "2026-01-01", "2026-02-28", price=100.0),
                self._line(self.plan_basico, "2026-03-01", price=150.0),
            ],
            currency_id=self.usd.id,
        )
        self.assertEqual(c10.currency_id, self.usd)
        self._compute("2026-03-31")
        expected = [
            # month, open, close, move, kind, open DOP, close DOP, move DOP, effect
            ("2026-01-01", 0, 100, 100, "new", 0, 6000, 6000, 0),
            ("2026-02-01", 100, 100, 0, "unchanged", 6000, 6200, 0, 200),
            ("2026-03-01", 100, 150, 50, "expansion", 6200, 9150, 3050, -100),
        ]
        rows = self._rows(contracts=c10).sorted("month")
        self.assertEqual(
            [
                (
                    str(r.month),
                    r.opening_mrr,
                    r.closing_mrr,
                    r.movement,
                    r.kind,
                    r.opening_mrr_company,
                    r.closing_mrr_company,
                    r.movement_company,
                    r.currency_effect,
                )
                for r in rows
            ],
            expected,
        )
        self.assertEqual(rows.currency_id, self.usd)
        self.assertEqual(rows.company_currency_id, self.dop)
        # Each row balances in company currency (R8).
        for row in rows:
            self.assertAlmostEqual(
                row.closing_mrr_company,
                row.opening_mrr_company + row.movement_company + row.currency_effect,
            )
        march = self._summary("2026-03-01")
        self.assertEqual(march.expansion_mrr, 3050.0)
        self.assertEqual(march.currency_effect, -100.0)
        self.assertEqual(march.closing_mrr, 9150.0)

    def test_04_freeze_date(self):
        """R12, R6 (acceptance test 4): frozen months keep their rows; the first
        open month takes its opening from the frozen closing."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        frozen_before = self._snapshot(
            self._rows().filtered(lambda r: r.month <= D("2026-02-01"))
        )
        frozen_ids = self._rows().filtered(lambda r: r.month <= D("2026-02-01")).ids
        self.company.contract_revenue_freeze_date = D("2026-02-28")
        self.c1.contract_line_ids.price_unit = 1800.0
        self.assertEqual(self.c1.contract_line_ids.monthly_recurring, 3600.0)
        self._compute("2026-04-15")

        frozen = self._rows().filtered(lambda r: r.month <= D("2026-02-01"))
        self.assertEqual(frozen.ids, frozen_ids, "frozen rows are never replaced")
        self.assertEqual(self._snapshot(frozen), frozen_before)
        self.assertEqual(self._row(self.c1, "2026-01-01").closing_mrr, 3000.0)
        self.assertEqual(self._row(self.c1, "2026-02-01").closing_mrr, 3000.0)
        march = self._row(self.c1, "2026-03-01")
        self.assertEqual(
            (march.opening_mrr, march.closing_mrr, march.kind, march.movement),
            (3000.0, 3600.0, "expansion", 600.0),
        )
        april = self._row(self.c1, "2026-04-01")
        self.assertEqual(
            (april.opening_mrr, april.closing_mrr, april.kind),
            (3600.0, 3600.0, "unchanged"),
        )
        self.assertEqual(self._summary("2026-03-01").expansion_mrr, 1600.0)
        self.assertEqual(self._summary("2026-03-01").closing_mrr, 11800.0)
        self.assertEqual(self._summary("2026-04-01").closing_mrr, 10300.0)
        # R7: reactivation looks at frozen rows too (C5 closed January above 0).
        self.assertEqual(self._row(self.c5, "2026-03-01").kind, "reactivation")

        with self.assertRaisesRegex(ValidationError, "last day of a month"):
            self.company.contract_revenue_freeze_date = D("2026-02-27")

        # A manager may move the date back: unfrozen months follow contract data.
        self.company.contract_revenue_freeze_date = D("2026-01-31")
        self._compute("2026-04-15")
        feb = self._row(self.c1, "2026-02-01")
        self.assertEqual(
            (feb.opening_mrr, feb.closing_mrr, feb.kind, feb.movement),
            (3000.0, 3600.0, "expansion", 600.0),
        )
        self.assertEqual(self._row(self.c1, "2026-01-01").closing_mrr, 3000.0)
        self.assertEqual(self._row(self.c1, "2026-03-01").kind, "unchanged")

    def test_04b_freeze_date_in_settings(self):
        """R12: the freeze date is a company setting in the Invoicing settings, and
        a date that is not a month end is refused there too."""
        settings = Form(self.env["res.config.settings"].with_company(self.company))
        settings.contract_revenue_freeze_date = D("2026-02-28")
        settings.save().execute()
        self.assertEqual(self.company.contract_revenue_freeze_date, D("2026-02-28"))
        settings = Form(self.env["res.config.settings"].with_company(self.company))
        settings.contract_revenue_freeze_date = D("2026-02-27")
        with self.assertRaisesRegex(ValidationError, "last day of a month"):
            settings.save().execute()

    def test_05_no_freeze_rewrites_history(self):
        """R12, R10 (acceptance test 5): without a freeze date an in-place price
        edit changes every month in which the line ran."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        self.c1.contract_line_ids.price_unit = 1800.0
        self._compute("2026-04-15")
        jan = self._row(self.c1, "2026-01-01")
        self.assertEqual((jan.kind, jan.closing_mrr), ("new", 3600.0))
        for month in ("2026-02-01", "2026-03-01", "2026-04-01"):
            row = self._row(self.c1, month)
            self.assertEqual(
                (row.opening_mrr, row.closing_mrr, row.kind),
                (3600.0, 3600.0, "unchanged"),
                month,
            )
        self.assertEqual(self._summary("2026-01-01").new_mrr, 9600.0)

    def test_06_archived_contract_and_section(self):
        """R1 (acceptance test 6): an archived contract counts; a section adds
        nothing."""
        c9 = self._contract(
            "C9",
            self.gamma,
            [
                {"display_type": "line_section", "name": "Servicios"},
                self._line(self.plan_basico, "2026-01-01"),
            ],
        )
        c9.active = False
        self._compute("2026-01-31")
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.contract_id, c9)
        self.assertEqual((rows.kind, rows.closing_mrr), ("new", 1500.0))

    def test_07_saving_a_contract_computes_nothing(self):
        """R11 (acceptance test 7): contract changes show only after the next
        computation."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        before = self._snapshot(self._rows())
        self.c1.contract_line_ids.price_unit = 1800.0
        self.c1.name = "C1 renamed"
        self._contract("C12", self.alfa, [self._line(self.plan_basico, "2026-01-01")])
        self.assertEqual(
            self._snapshot(self._rows()),
            [(r[0], "C1 renamed" if r[1] == "C1" else r[1], *r[2:]) for r in before],
        )

    def test_08_negative_sum_counts_as_zero(self):
        """R4: a contract whose lines sum below 0 has MRR 0 (no row)."""
        contract = self._contract(
            "Credit",
            self.alfa,
            [
                self._line(self.plan_basico, "2026-01-01"),
                self._line(self.plan_basico, "2026-01-01", price=-2000.0),
            ],
        )
        self._compute("2026-02-15")
        self.assertFalse(self._rows(contracts=contract))

    def test_09_service_through_last_day(self):
        """R3, R5: a line that ends on the 15th is gone from that month's closing;
        one that ends on the last day counts in it and is lost the next month."""
        mid = self._contract(
            "Mid", self.alfa, [self._line(self.plan_basico, "2026-01-01", "2026-03-15")]
        )
        end = self._contract(
            "End", self.beta, [self._line(self.plan_basico, "2026-01-01", "2026-03-31")]
        )
        self._compute("2026-04-30")
        self.assertEqual(self._row(mid, "2026-03-01").kind, "churn")
        self.assertFalse(self._row(mid, "2026-04-01"))
        self.assertEqual(self._row(end, "2026-03-01").kind, "unchanged")
        self.assertEqual(self._row(end, "2026-04-01").kind, "churn")

    def test_10_in_progress_month_uses_as_of_date(self):
        """R5: the as-of month is measured on the as-of date, not its month end."""
        contract = self._contract(
            "Late", self.alfa, [self._line(self.plan_basico, "2026-03-20")]
        )
        self._compute("2026-03-15")
        self.assertFalse(self._rows(contracts=contract))
        self._compute("2026-03-20")
        row = self._rows(contracts=contract)
        self.assertEqual((row.kind, row.in_progress), ("new", True))

    @freeze_time("2026-02-10")
    def test_11_default_as_of_today(self):
        """R10: the as-of date defaults to today; months after it are not computed;
        start month is the earliest start among counting lines."""
        self._create_main_scenario()
        self.company._contract_revenue_compute()
        rows = self._rows()
        self.assertEqual(set(rows.mapped("month")), {D("2026-01-01"), D("2026-02-01")})
        february = rows.filtered(lambda r: r.month.month == 2)
        self.assertTrue(all(february.mapped("in_progress")))
        self.assertFalse(any((rows - february).mapped("in_progress")))

    def test_12_cancelled_line_removes_rows(self):
        """R1, R10: a line cancelled after a computation disappears from the next
        one, and the month's rows are replaced."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        self.c3.contract_line_ids.is_canceled = True
        self._compute("2026-04-15")
        self.assertFalse(self._rows(contracts=self.c3))
        self.assertEqual(len(self._rows()), 16)

    def test_13_contract_dropped_after_freeze_churns(self):
        """R6, R12: a contract whose frozen month closed above 0 and that no longer
        has counting lines churns in the first open month."""
        self._create_main_scenario()
        self._compute("2026-04-15")
        self.company.contract_revenue_freeze_date = D("2026-03-31")
        self.c2.contract_line_ids.is_canceled = True
        self._compute("2026-04-15")
        april = self._row(self.c2, "2026-04-01")
        self.assertEqual(
            (april.opening_mrr, april.closing_mrr, april.kind, april.movement),
            (4000.0, 0.0, "churn", -4000.0),
        )

    def test_14_cron_computes_each_company(self):
        """R10, R50: the daily scheduled action computes every company."""
        cron = self.env.ref("contract_revenue_report.ir_cron_contract_revenue_compute")
        self.assertEqual(cron.interval_type, "days")
        self.assertEqual(cron.interval_number, 1)
        self._create_main_scenario()
        other = self.env["res.company"].create({"name": "Otra Empresa SRL"})
        c11 = self._contract(
            "C11",
            self.alfa,
            [self._line(self.plan_basico, "2026-01-01")],
            company=other,
        )
        # The cron's own trigger opens a new cursor, which cannot see this test's
        # data: run its server action (the cron's code) in the test transaction.
        with freeze_time("2026-04-15"):
            cron.ir_actions_server_id.with_user(cron.user_id).run()
        self.assertEqual(len(self._rows()), 19)
        self.assertEqual(len(self._rows(company=other)), 4)
        self.assertEqual(self._rows(company=other).contract_id, c11)
