# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The setup page (R3) and the company data of R29-R31 and R88."""

from odoo.exceptions import AccessError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.models.lookup import Collector

from .common import D, DoPayrollCase


@tagged("post_install", "-at_install")
class TestSetup(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls.Setup = cls.env["l10n_do.payroll.setup"]
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll"], ["es_DO"], overwrite=True
        )

    def open_setup(self, user=None):
        action = self.Setup.with_user(user or self.manager).action_open()
        return self.Setup.with_user(user or self.manager).browse(action["res_id"])

    def test_r3_r88_open_creates_partners(self):
        """R88: the page creates the TSS and DGII partners when missing, with no
        tax ID; opening it again does not duplicate them."""
        setup = self.open_setup()
        self.assertEqual(setup.company_id, self.company)
        tss = self.company.l10n_do_tss_partner_id
        dgii = self.company.l10n_do_dgii_partner_id
        self.assertEqual(tss.name, "Tesorería de la Seguridad Social")
        self.assertEqual(dgii.name, "Dirección General de Impuestos Internos")
        self.assertFalse(tss.vat or dgii.vat)
        self.open_setup()
        self.assertEqual(self.company.l10n_do_tss_partner_id, tss)
        self.assertEqual(
            self.env["res.partner"].search_count(
                [("name", "=", "Tesorería de la Seguridad Social")]
            ),
            1,
        )

    def test_r3_shows_missing_items(self):
        """R3: the page shows which items are still empty."""
        setup = self.open_setup()
        self.assertIn("Tasa SRL", setup.with_context(lang="es_DO").missing_items)
        self.assertIn("DO_COMPANY_SIZE", setup.missing_items)
        self.assertIn("DO_SRL_RATE", setup.missing_items)

    def test_r29_r31_size_and_srl(self):
        """R29, R31 (test 43): the size tier and the SRL rate are dated company
        figures; the page adds a version from the date given."""
        setup = self.open_setup()
        with Form(setup) as form:
            form.size = "mediana"
            form.srl_rate = 1.10
            form.date_from = D(2026, 1, 1)
        setup.action_apply()
        Parameter = self.env["base.time.parameter"]
        self.assertEqual(
            Parameter.l10n_do_get_figure(
                "DO_COMPANY_SIZE", D(2026, 3, 1), self.company
            ),
            "mediana",
        )
        self.assertEqual(
            Parameter.l10n_do_get_figure("DO_SRL_RATE", D(2026, 3, 1), self.company),
            1.10,
        )
        collector = Collector()
        Parameter.l10n_do_get_figure(
            "DO_SRL_RATE", D(2025, 12, 1), self.company, collector=collector
        )
        self.assertTrue(collector.errors, "nothing before the date given")
        setup = self.open_setup()
        self.assertEqual(setup.size, "mediana")
        self.assertEqual(setup.srl_rate, 1.10)
        self.assertNotIn("DO_SRL_RATE", setup.missing_items)
        # Applying again without a change adds nothing.
        count = self.Version.search_count([("company_id", "=", self.company.id)])
        setup.action_apply()
        self.assertEqual(
            self.Version.search_count([("company_id", "=", self.company.id)]), count
        )

    def test_r30_minimum_wage_by_sector(self):
        """R30: the private non-sectorised sector (the default) uses the minimum
        wage of the company's tier; another sector uses the company's own
        figure."""
        self.assertEqual(self.company.l10n_do_payroll_sector, "privado_no_sectorizado")
        self._company_figure("DO_COMPANY_SIZE", "mediana", D(2025, 1, 1))
        collector = Collector()
        wage = self.company.l10n_do_min_wage(D(2026, 3, 1), collector)
        self.assertEqual(wage, 27489.60)
        self.assertIn("DO_MIN_WAGE_MEDIUM", collector.figures)
        self.company.l10n_do_payroll_sector = "otro_sector"
        collector = Collector()
        self.assertIsNone(self.company.l10n_do_min_wage(D(2026, 3, 1), collector))
        self.assertIn("DO_MIN_WAGE_COMPANY", collector.errors[0])
        self._company_figure("DO_MIN_WAGE_COMPANY", 30000.0, D(2026, 1, 1))
        self.assertEqual(
            self.company.l10n_do_min_wage(D(2026, 3, 1), Collector()), 30000.0
        )

    def test_r30_size_missing(self):
        """R29: without a size tier the minimum wage cannot be found, and the
        lookup names the tier."""
        collector = Collector()
        self.assertIsNone(self.company.l10n_do_min_wage(D(2026, 3, 1), collector))
        self.assertIn("DO_COMPANY_SIZE", collector.errors[0])

    def test_r3_officer_cannot_change_setup(self):
        """R3, R92: the page is for payroll managers."""
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.open_setup(user=self.officer)

    def test_r3_menu(self):
        menu = self.env.ref("l10n_do_payroll.menu_setup")
        self.assertEqual(
            menu.parent_id, self.env.ref("payroll.payroll_menu_configuration")
        )
        self.assertTrue(self.env.ref("l10n_do_payroll.menu_decisions"))
