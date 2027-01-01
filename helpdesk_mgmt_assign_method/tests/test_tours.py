# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V3 (H6): the team form and the ticket form in the browser."""

from odoo import Command
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestTours(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.ana = Users.create({"name": "Ana Ficticia", "login": "ana.tour"})
        cls.luis = Users.create({"name": "Luis Ficticio", "login": "luis.tour"})
        cls.team = cls.env["helpdesk.ticket.team"].create(
            {
                "name": "Equipo Recorrido",
                "user_ids": [Command.set([cls.ana.id, cls.luis.id])],
            }
        )
        cls.env["helpdesk.ticket"].create(
            {
                "name": "Abierto de Luis",
                "description": "d",
                "team_id": cls.team.id,
                "user_id": cls.luis.id,
            }
        )

    def test_team_then_ticket(self):
        """H6: the manager sets the balanced method on the team form; a new
        ticket of the team, in the ticket form, goes to the least loaded
        member."""
        self.start_tour(
            f"/odoo/action-helpdesk_mgmt.helpdesk_ticket_team_action/{self.team.id}",
            "helpdesk_mgmt_assign_method_team",
            login="admin",
        )
        self.assertEqual(self.team.assign_method, "balanced")
        self.start_tour(
            "/odoo/action-helpdesk_mgmt.helpdesk_ticket_action/new",
            "helpdesk_mgmt_assign_method_ticket",
            login="admin",
        )
        ticket = self.env["helpdesk.ticket"].search(
            [("name", "=", "Ticket del recorrido")]
        )
        self.assertEqual(len(ticket), 1)
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.user_id, self.ana)
