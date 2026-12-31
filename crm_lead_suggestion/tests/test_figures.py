# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import tagged

from .common import SuggestionCommon


@tagged("post_install", "-at_install")
class TestFigures(SuggestionCommon):
    def test_73_figures_by_user(self):
        """R160 (test 73): suggestions used and not useful, by user."""
        Suggestion = self.env["crm.lead.suggestion"].sudo()
        o2 = self._make_opportunity(self.c1, user_id=self.u2.id, name="Otra")
        base = {"lead_id": self.o1.id, "company_id": self.c1.id}
        Suggestion.create(dict(base, user_id=self.u1.id, reply_used=True))
        Suggestion.create(dict(base, user_id=self.u1.id, feedback="not_useful"))
        Suggestion.create(dict(base, user_id=self.u1.id))
        Suggestion.create(
            {"lead_id": o2.id, "company_id": self.c1.id, "user_id": self.u2.id}
        )
        rows = Suggestion._read_group(
            [("company_id", "=", self.c1.id)],
            ["user_id"],
            ["__count", "is_used:sum", "is_not_useful:sum"],
        )
        figures = {user: (count, used, not_useful) for user, count, used, not_useful in rows}
        self.assertEqual(figures[self.u1], (3, 1, 1))
        self.assertEqual(figures[self.u2], (1, 0, 0))
        # An activity created also counts as used.
        suggestion = Suggestion.search([("user_id", "=", self.u2.id)])
        suggestion.activity_created = True
        self.assertEqual(suggestion.is_used, 1)
        self.assertEqual(suggestion.team_id, o2.team_id)

    def test_160_report_menu(self):
        """R160: the menu is for sales managers; the pivot groups by user."""
        menu = self.env.ref("crm_lead_suggestion.crm_lead_suggestion_menu_report")
        self.assertEqual(
            menu.group_ids, self.env.ref("sales_team.group_sale_manager")
        )
        self.assertEqual(menu.parent_id, self.env.ref("crm.crm_menu_report"))
        action = self.env.ref("crm_lead_suggestion.crm_lead_suggestion_action")
        self.assertIn("pivot", action.view_mode)
        self.assertIn("graph", action.view_mode)
        self.assertIn("list", action.view_mode)
