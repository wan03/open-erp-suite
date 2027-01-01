# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V3 (H6): the leave option on the team form, in the browser."""

from odoo import Command
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestTours(HttpCase):
    def test_team_leave_option(self):
        """H6: the option shows once the team assigns automatically, and is
        saved."""
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create({"name": "Ana Ficticia", "login": "ana.leave.tour"})
        )
        team = self.env["helpdesk.ticket.team"].create(
            {"name": "Equipo Recorrido", "user_ids": [Command.set(user.ids)]}
        )
        self.start_tour(
            f"/odoo/action-helpdesk_mgmt.helpdesk_ticket_team_action/{team.id}",
            "helpdesk_mgmt_assign_method_hr_holidays",
            login="admin",
        )
        self.assertEqual(team.assign_method, "sequential")
        self.assertTrue(team.assign_tickets_to_users_on_leave)
