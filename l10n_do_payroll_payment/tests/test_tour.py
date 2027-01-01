# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser tours of the screens of l10n_do_payroll_payment (R47, R50), in
Spanish."""

from odoo.tests import HttpCase, tagged

from .common import D, DoPaymentData


@tagged("post_install", "-at_install")
class TestTours(DoPaymentData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_payment()
        cls.env.ref("base.user_admin").write(
            {
                "lang": "es_DO",
                "company_ids": [(4, cls.company.id)],
                "company_id": cls.company.id,
            }
        )
        # On a fresh database, the first request in Spanish reads the
        # translation files of every installed module; do it once here, not
        # while the browser waits.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )

    def test_50_settings(self):
        """R50: an administrator chooses "Correo y móvil de trabajo" in the
        payroll settings."""
        self.start_tour(
            "/odoo/action-payroll.payroll_configuration_action",
            "l10n_do_payroll_payment_settings_tour",
            login="admin",
        )
        self.assertEqual(self.company.l10n_do_payroll_bank_contact, "work")

    def test_47_employee(self):
        """R47: the payroll manager records the date Ana accepted payment by
        transfer."""
        self.start_tour(
            f"/odoo/action-hr.open_view_employee_list_my/{self.ana.id}",
            "l10n_do_payroll_payment_employee_tour",
            login=self.manager.login,
        )
        self.assertEqual(self.ana.l10n_do_transfer_accepted_date, D(2025, 1, 2))
