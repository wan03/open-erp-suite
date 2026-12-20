# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .common import L10nDoMisReportsCommon


@tagged("post_install", "-at_install")
class TestWizard(L10nDoMisReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_do1()
        # Fixture DO-2 (acceptance test 15): fiscal year ending 30 June
        cls.company3 = cls._create_do_company(
            "Agrícola Ficticia, SRL", "199000021", fy_month=6, fy_day=30
        )
        c3 = cls.company3
        bank3 = cls._bank_journal(c3).default_account_id
        misc3 = cls._general_journal(c3)
        cls._entry(
            c3, misc3, "2026-01-05", [(bank3, 100000, 0), ("31010300", 0, 100000)]
        )
        cls._entry(c3, misc3, "2026-06-15", [("61010100", 10000, 0), (bank3, 0, 10000)])
        cls._entry(c3, misc3, "2026-07-15", [("61010100", 4000, 0), (bank3, 0, 4000)])

    def test_09_annex_needs_fiscal_year_end(self):
        """Acceptance test 9. R42: A-1/B-1 need a fiscal year end date."""
        for statement in ("B1", "A1"):
            wizard = self._wizard(statement=statement, date_to="2026-11-30")
            with self.assertRaises(UserError) as err:
                wizard.action_show()
            self.assertIn("31/12/2025", str(err.exception))

    def test_15_other_fiscal_year(self):
        """Acceptance test 15. R18, R41, R42 with a fiscal year ending 30 June."""
        c3 = self.company3
        bs = self._instance("BS", "2026-07-31", company=c3, comparative=False)
        self.assertEqual(bs.period_ids.mapped("name"), ["Al 31/07/2026"])
        self.assertEqual(str(bs.period_ids.date_from), "2026-07-01")
        self.assertAmounts(
            self._values(bs),
            {
                "bs_a1": [86000.00],
                "bs_e1": [100000.00],
                "bs_e5": [-10000.00],
                "bs_e6": [-4000.00],
                "bs_t5": [86000.00],
                "bs_chk": [0.0],
            },
        )
        pl = self._instance("PL", "2026-07-31", company=c3, comparative=True)
        self.assertEqual(
            pl.period_ids.sorted("sequence").mapped("name"),
            ["Del 01/07/2026 al 31/07/2026", "Del 01/07/2025 al 31/07/2025"],
        )
        values = self._values(pl)
        self.assertAmounts(
            values, {"pl_g1": [4000.00, None], "pl_r8": [-4000.00, None]}
        )
        for kpi, cols in values.items():
            if not kpi.startswith("pl_h"):
                self.assertTrue(cols[1] is None or round(cols[1], 2) == 0, kpi)
        b1 = self._instance("B1", "2026-06-30", company=c3)
        self.assertEqual(
            b1.period_ids.mapped("name"), ["Año fiscal 01/07/2025 – 30/06/2026"]
        )
        self.assertAmounts(
            self._values(b1), {"b1_6_1": [10000.00], "b1_14": [-10000.00]}
        )
        with self.assertRaises(UserError):
            self._wizard(company=c3, statement="B1", date_to="2026-07-31").action_show()

    @freeze_time("2026-11-30")
    def test_15_default_end_date(self):
        """Acceptance test 15 and R40: default end date is the last closed FY end."""
        wizard = (
            self.env["l10n_do.financial.statement.wizard"]
            .with_company(self.company3)
            .new({})
        )
        defaults = wizard.with_company(self.company3).default_get(
            ["company_id", "date_to", "statement", "comparative", "show_details"]
        )
        self.assertEqual(defaults["company_id"], self.company3.id)
        self.assertEqual(str(defaults["date_to"]), "2026-06-30")
        self.assertEqual(defaults["statement"], "BS")
        self.assertTrue(defaults["comparative"])
        self.assertFalse(defaults["show_details"])
        defaults = (
            self.env["l10n_do.financial.statement.wizard"]
            .with_company(self.company)
            .default_get(["company_id", "date_to"])
        )
        self.assertEqual(defaults["company_id"], self.company.id)
        self.assertEqual(str(defaults["date_to"]), "2025-12-31")

    def test_16_other_chart(self):
        """Acceptance test 16. R4, R40: only companies with the Dominican chart."""
        generic = self.env["res.company"].create({"name": "Generic Ficticia Ltd"})
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=generic, install_demo=False
        )
        self.env.user.company_ids |= generic
        wizard = self._wizard()
        self.assertIn(self.company, wizard.allowed_company_ids)
        self.assertNotIn(generic, wizard.allowed_company_ids)
        user = new_test_user(
            self.env,
            login="generic_accountant",
            groups="account.group_account_user",
            company_id=generic.id,
            company_ids=[Command.set(generic.ids)],
        )
        with self.assertRaises(UserError) as err:
            self.env["l10n_do.financial.statement.wizard"].with_user(user).default_get(
                ["company_id"]
            )
        self.assertIn("Dominican chart of accounts", str(err.exception))
        with self.assertRaises(UserError):
            self._wizard(
                company=generic, statement="BS", date_to="2026-12-31"
            ).action_show()

    def test_41_accountant_user(self):
        """R40, R41: a user who may read MIS instances gets a temporary instance."""
        user = new_test_user(
            self.env,
            login="do_accountant",
            groups="account.group_account_user",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        wizard = (
            self.env["l10n_do.financial.statement.wizard"]
            .with_user(user)
            .with_company(self.company)
            .create({"statement": "PL", "date_to": "2026-12-31"})
        )
        self.assertEqual(wizard.company_id, self.company)
        action = wizard.action_show()
        self.assertEqual(action["res_model"], "mis.report.instance")
        # MIS's preview widget reads its instance from the action context
        self.assertEqual(action["context"]["active_model"], "mis.report.instance")
        self.assertEqual(action["context"]["active_id"], action["res_id"])
        instance = (
            self.env["mis.report.instance"].with_user(user).browse(action["res_id"])
        )
        self.assertTrue(instance.temporary)
        self.assertEqual(instance.create_uid, user)
        result = instance.compute()
        self.assertTrue(result["body"])

    def test_43_name_without_tax_id(self):
        """R43: the RNC part is left out when the company has no tax ID."""
        self.company2.vat = False
        instance = self._instance("PL", "2026-12-31", company=self.company2)
        self.assertEqual(
            instance.name,
            "DO – Income statement by nature (NIIF for SMEs) — "
            "Otra Empresa Ficticia, SRL — 31/12/2026",
        )

    def test_42_leap_year(self):
        """R42: comparative column of 29 February is 28 February."""
        instance = self._instance("BS", "2028-02-29", comparative=True)
        self.assertEqual(
            instance.period_ids.sorted("sequence").mapped("name"),
            ["Al 29/02/2028", "Al 28/02/2027"],
        )

    def test_45_wizard_changes_nothing(self):
        """R45: the wizard does not modify the templates, accounts or entries."""
        report = self.env.ref("l10n_do_mis_reports.mis_report_do_bs")
        write_dates = (
            report.write_date,
            self.bank.write_date,
            self.env["account.move"]
            .search([("company_id", "=", self.company.id)])
            .mapped("write_date"),
        )
        self._instance("BS", "2026-12-31")
        self.env.flush_all()
        self.assertEqual(
            write_dates,
            (
                report.write_date,
                self.bank.write_date,
                self.env["account.move"]
                .search([("company_id", "=", self.company.id)])
                .mapped("write_date"),
            ),
        )
