# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import ABTestCase


@tagged("post_install", "-at_install")
class TestTour(ABTestCase):
    """A manager turns on an A/B test in the browser (standards/testing.md):
    R40, R41."""

    def test_tour_turn_on_ab_test(self):
        """R40, R41: on a draft automation, a manager opens the email step,
        turns on the A/B test, gives version B the template MT5 and saves."""
        self.user_automation.group_ids += self.env.ref(
            "sales_team.group_sale_salesman_all_leads"
        )
        conf = self._create_configuration(
            "Subject test", domain="[('name', '=like', 'AB %')]"
        )
        step = self._create_step(conf, "Welcome", "mail")
        action = "automation_oca.automation_configuration_act_window"
        self.start_tour(
            f"/odoo/action-{action}/{conf.id}",
            "automation_oca_ab_test_tour",
            login="automation_manager",
        )
        self.assertTrue(step.ab_enabled)
        self.assertEqual(step.ab_variant_ids.mapped("code"), ["A", "B"])
        variant_b = self.variant(step, "B")
        self.assertEqual(variant_b.mail_template_id, self.mt5)
        self.assertEqual(variant_b.mailing_id.subject, "Welcome [B]")
        self.assertEqual(step.ab_mode, "winner")
        self.assertEqual(step.ab_test_share, 20)
