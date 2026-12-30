# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import GoalCase


@tagged("post_install", "-at_install")
class TestTour(GoalCase):
    """A manager sets a goal on an automation in the browser
    (standards/testing.md): R10, R16, R33."""

    def test_tour_set_goal(self):
        """R10, R16, R33: on a started automation with no goal, a manager
        picks "The document itself" as goal, a 14-day window and the
        "clicked" basis, saves, checks goals now and sees the figures."""
        self.user_automation.group_ids += self.env.ref(
            "sales_team.group_sale_salesman_all_leads"
        )
        g1, _e1, _e2, _e3 = self._create_g1(goal_kind="none")
        g1.start_automation()
        g1.run_automation()
        self.lead_1.action_set_won()
        self.start_tour(
            f"/odoo/action-automation_oca.automation_configuration_act_window/"
            f"{g1.id}",
            "automation_oca_goal_tour",
            login="automation_manager",
        )
        self.assertRecordValues(
            g1,
            [
                {
                    "goal_kind": "document",
                    "attribution_days": 14,
                    "attribution_basis": "click",
                    "goal_stop": True,
                }
            ],
        )
