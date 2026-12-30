# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 35 (R80, R82) as a browser journey (standards/testing.md)."""

from odoo.tests import new_test_user, tagged

from .common import AutomationWhatsAppCase


@tagged("post_install", "-at_install")
class TestTour(AutomationWhatsAppCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tour_user = new_test_user(
            cls.env,
            login="wa_automation_tour",
            name="Tina Tour",
            email="tina.tour@example.com",
            # an automation manager who reads figures, not a WhatsApp user (R5)
            groups="base.group_user,base.group_partner_manager,"
            "automation_oca.group_automation_manager,"
            "mass_mailing.group_mass_mailing_user",
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
        )

    def test_35_whatsapp_step_journey(self):
        """Test 35 (R80, R82), R5: an automation manager without WhatsApp
        rights builds a WhatsApp step with gateway G1 and template T1 in the
        browser, then opens its step mailing in the reduced WhatsApp form."""
        self.assertFalse(self.tour_user.has_group("mail_gateway.gateway_user"))
        self.start_tour(
            "/odoo",
            "automation_oca_whatsapp_step_tour",
            login="wa_automation_tour",
        )
        configuration = self.env["automation.configuration"].search(
            [("name", "=", "Order notice")]
        )
        self.assertEqual(len(configuration), 1)
        self.assertEqual(configuration.model_id.model, "res.partner")
        step = configuration.automation_step_ids
        self.assertEqual(step.step_type, "whatsapp")
        self.assertEqual(step.whatsapp_gateway_id, self.g1)
        self.assertEqual(step.whatsapp_template_id, self.t1)
        self.assertEqual(step.mailing_id.mailing_type, "whatsapp")
        self.start_tour(
            f"/odoo/action-automation_oca.automation_configuration_act_window/"
            f"{configuration.id}",
            "automation_oca_whatsapp_step_mailing_tour",
            login="wa_automation_tour",
        )
        self.assertEqual(step.mailing_id.name, "Order ready")
