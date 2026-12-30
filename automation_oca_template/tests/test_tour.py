# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from odoo.addons.mail.tests.common import mail_new_test_user


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    """Acceptance test 34 of specs/automation_oca_phase2.md as a browser
    journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = mail_new_test_user(
            cls.env,
            login="template_tour",
            name="Teo Tour",
            email="teo.tour@example.com",
            groups="base.group_user,automation_oca.group_automation_manager,"
            "mass_mailing.group_mass_mailing_user,sales_team.group_sale_salesman",
            tz="UTC",
        )

    def test_34_start_from_a_template(self):
        """Test 34 (R73): New, "Start from a template", "Bring back quiet
        contacts", keep the name, confirm: the new automation's form opens
        in draft, and step "We miss you" shows its A/B test with two
        versions."""
        Configuration = self.env["automation.configuration"]
        before = Configuration.search([])
        self.start_tour(
            "/odoo/action-automation_oca.automation_configuration_act_window",
            "automation_oca_template_start_from_template_tour",
            login="template_tour",
        )
        automation = Configuration.search([]) - before
        self.assertEqual(len(automation), 1)
        self.assertEqual(automation.name, "Bring back quiet contacts")
        self.assertEqual(automation.state, "draft")
        self.assertEqual(automation.model, "res.partner")
        step = automation.automation_step_ids.filtered(
            lambda s: s.name == "We miss you"
        )
        self.assertTrue(step.ab_enabled)
        self.assertEqual(step.ab_variant_ids.mapped("code"), ["A", "B"])
