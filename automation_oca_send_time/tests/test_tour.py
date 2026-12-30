# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from odoo.addons.mail.tests.common import mail_new_test_user


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    """R60, R64 as a browser journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = mail_new_test_user(
            cls.env,
            login="send_time_tour",
            name="Tina Tour",
            email="tina.tour@example.com",
            groups="base.group_user,automation_oca.group_automation_manager",
            tz="UTC",
        )
        model_partner = cls.env["ir.model"]._get("res.partner")
        template = cls.env["mail.template"].create(
            {
                "name": "MT6",
                "model_id": model_partner.id,
                "subject": "Hello",
                "body_html": "<p>Hello</p>",
            }
        )
        cls.configuration = cls.env["automation.configuration"].create(
            {
                "name": "Office hours",
                "model_id": model_partner.id,
                "editable_domain": "[('email', '=', 'ida@example.com')]",
                "is_periodic": False,
            }
        )
        cls.step = cls.env["automation.configuration.step"].create(
            {
                "name": "Hello",
                "configuration_id": cls.configuration.id,
                "step_type": "mail",
                "trigger_type": "start",
                "mail_template_id": template.id,
                "send_tz": "UTC",
            }
        )

    def test_r60_r64_set_sending_window(self):
        """R60, R64: an automation manager puts a step within a sending window
        and reads the summary on the step form."""
        self.assertEqual(self.step.send_time_mode, "any")
        self.start_tour(
            f"/odoo/action-automation_oca.automation_configuration_act_window/"
            f"{self.configuration.id}",
            "automation_oca_send_time_window_tour",
            login="send_time_tour",
        )
        self.assertEqual(self.step.send_time_mode, "window")
        self.assertEqual(
            self.step.send_time_summary,
            "Runs Monday to Friday, 09:00 to 17:00, in the recipient's time zone "
            "(fallback UTC)",
        )
