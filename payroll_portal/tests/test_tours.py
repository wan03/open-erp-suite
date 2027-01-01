# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journeys of specs/payroll_payment_batch.md, section H: acceptance
test 42 (on a desktop and on a phone-sized screen) and the settings page of
R65, in Spanish."""

from odoo.tests import HttpCase, tagged

from .common import ANA, MANAGER, PayrollPortalData


class PortalTourCase(PayrollPortalData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()
        # On a fresh database, the first request in Spanish reads the
        # translation files of every installed module; do it once here, not
        # while the browser waits.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )


@tagged("post_install", "-at_install")
class TestEmployeeTour(PortalTourCase):
    def test_42_employee_journey(self):
        """Test 42 (R55, R57): Ana logs into the portal, opens Volantes de
        pago, opens SLIP/101 and sees its PDF and the Descargar button."""
        self.start_tour("/my", "payroll_portal_employee_tour", login=ANA)


@tagged("post_install", "-at_install")
class TestEmployeeTourPhone(PortalTourCase):
    browser_size = "375x667"

    def test_42_employee_journey_phone(self):
        """Test 42 (R55, R57) on a phone-sized screen."""
        self.start_tour("/my", "payroll_portal_employee_tour", login=ANA)


@tagged("post_install", "-at_install")
class TestSettingsTour(PortalTourCase):
    def test_65_settings_journey(self):
        """R65: the payroll manager sets "Al pagarlo" and turns the email on
        from Nómina › Configuración › Volantes en el portal."""
        self.start_tour(
            "/odoo/action-payroll.hr_payslip_action",
            "payroll_portal_settings_tour",
            login=MANAGER,
        )
        self.assertEqual(self.company.payroll_portal_publish, "paid")
        self.assertTrue(self.company.payroll_portal_notify)


@tagged("post_install", "-at_install")
class TestFormerTour(PortalTourCase):
    def test_36_choice_journey(self):
        """Test 36 (b) (R65, R68, R70): the payroll manager reads that nothing
        is decided, with one former employee with a portal login, and
        chooses 90 days after leaving from 2026-07-01, with the adviser."""
        self.start_tour(
            "/odoo/action-payroll.hr_payslip_action",
            "payroll_portal_former_tour",
            login=MANAGER,
        )
        choice = self.env["payroll.portal.former.policy"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(
            (
                choice.option_id.code,
                choice.days,
                str(choice.date_from),
                choice.adviser,
                choice.user_id,
            ),
            ("plazo", 90, "2026-07-01", "Abogada laboral (ficticia)", self.manager),
        )
