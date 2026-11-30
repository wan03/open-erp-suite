# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from odoo.addons.mail.tests.common import mail_new_test_user


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    """Acceptance test 24 as a browser journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = mail_new_test_user(
            cls.env,
            login="automation_tour",
            name="Tomas Tour",
            email="tomas.tour@example.com",
            groups="base.group_user,automation_oca.group_automation_manager,"
            "mass_mailing.group_mass_mailing_user,sales_team.group_sale_salesman",
        )
        cls.sms_template = cls.env["sms.template"].create(
            {
                "name": "ST1",
                "model_id": cls.env["ir.model"]._get_id("crm.lead"),
                "body": "Hello, see https://example.com/sms-offer",
            }
        )

    def test_at24_sms_step_and_step_mailing(self):
        """AT-24 (R12, R15, R16): create an automation on leads with a root SMS
        step and open its step mailing, which is an SMS mailing."""
        self.start_tour(
            "/odoo",
            "automation_oca_mass_mailing_sms_step_tour",
            login="automation_tour",
        )
        configuration = self.env["automation.configuration"].search(
            [("name", "=", "Spring texts")]
        )
        self.assertEqual(len(configuration), 1)
        self.assertEqual(configuration.campaign_id.title, "Spring texts")
        step = configuration.automation_step_ids
        self.start_tour(
            f"/odoo/action-automation_oca.automation_configuration_act_window/"
            f"{configuration.id}",
            "automation_oca_mass_mailing_step_mailing_tour",
            login="automation_tour",
        )
        self.assertEqual(step.step_type, "sms")
        self.assertEqual(step.sms_template_id, self.sms_template)
        self.assertTrue(step.sms_allow_unsubscribe)
        self.assertEqual(step.mailing_id.mailing_type, "sms")
        self.assertEqual(step.mailing_id.subject, "Text welcome")
