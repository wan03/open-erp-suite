# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R1, R2 and R13 of specs/l10n_do_payroll_filings.md: the module, the
companies it acts for and who sees its menu."""

from odoo.exceptions import UserError
from odoo.modules.module import get_manifest
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import DoPayrollCase

D_E1 = (
    "La nómina dominicana solo se calcula para empresas de República Dominicana "
    "con moneda DOP."
)


@tagged("post_install", "-at_install")
class TestModule(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._spanish()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll_tss"], ["es_DO"], overwrite=True
        )

    def test_r1_manifest(self):
        """R1: version, licence, author and status; its only dependency is the
        Dominican payroll."""
        manifest = get_manifest("l10n_do_payroll_tss")
        self.assertEqual(
            (
                manifest["version"],
                manifest["license"],
                manifest["author"],
                manifest["development_status"],
            ),
            ("19.0.1.0.0", "AGPL-3", "open-erp-suite contributors", "Alpha"),
        )
        self.assertEqual(manifest["depends"], ["l10n_do_payroll"])

    def test_r2_dominican_companies_only(self):
        """R2: a filing for a company outside the Dominican Republic, or not in
        DOP, is refused with the payroll's message D-E1."""
        self.company._l10n_do_payroll_check_filing_company()
        other = self.env["res.company"].create(
            {"name": "Otra Empresa de Prueba", "country_id": self.env.ref("base.us").id}
        )
        # A second company has a bank journal (payment providers need one).
        self.env["account.chart.template"].try_loading(
            "generic_coa", other, install_demo=False
        )
        self.assertTrue(
            self.env["account.journal"].search(
                [("company_id", "=", other.id), ("type", "=", "bank")]
            )
        )
        self.company.currency_id = self.env.ref("base.USD")
        for company in (self.company, other):
            with self.subTest(company=company.name):
                with self.assertRaises(UserError) as error:
                    company.with_context(
                        lang="es_DO"
                    )._l10n_do_payroll_check_filing_company()
                self.assertEqual(str(error.exception), D_E1)

    def test_r13_menu(self):
        """R13: the menu Payroll › Filings is for payroll officers and managers
        only, and reads in Spanish."""
        menu = self.env.ref("l10n_do_payroll_tss.menu_filings")
        self.assertEqual(menu.group_ids, self.env.ref("payroll.group_payroll_user"))
        self.assertEqual(menu.with_context(lang="es_DO").name, "Presentaciones")
        self.assertTrue(self.officer.has_group("payroll.group_payroll_user"))
        self.assertFalse(self.hr_user.has_group("payroll.group_payroll_user"))
        self.assertFalse(self.accountant.has_group("payroll.group_payroll_user"))
