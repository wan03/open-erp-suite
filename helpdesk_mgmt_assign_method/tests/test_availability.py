# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V3 (feature H6) and issue #298: a ticket is never assigned
automatically to someone archived, without an internal account, or outside
the ticket's company; when nobody is available it stays unassigned and the
team leader sees it."""

from odoo import Command
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestAvailability(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create(
            {"name": "Otra Empresa Ficticia"}
        )
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.ana = Users.create({"name": "Ana Ficticia", "login": "ana.assign"})
        cls.luis = Users.create({"name": "Luis Ficticio", "login": "luis.assign"})
        cls.marta = Users.create({"name": "Marta Ficticia", "login": "marta.assign"})
        cls.leader = Users.create(
            {
                "name": "Jefa Ficticia",
                "login": "jefa.assign",
                "group_ids": [
                    Command.link(
                        cls.env.ref("helpdesk_mgmt.group_helpdesk_user_own").id
                    )
                ],
            }
        )
        cls.team = cls.env["helpdesk.ticket.team"].create(
            {
                "name": "Equipo Ficticio",
                "company_id": cls.company.id,
                "user_id": cls.leader.id,
                "user_ids": [Command.set([cls.ana.id, cls.luis.id, cls.marta.id])],
                "assign_method": "balanced",
            }
        )

    def _ticket(self, **extra):
        vals = {
            "name": "Ticket ficticio",
            "description": "Descripción",
            "team_id": self.team.id,
            **extra,
        }
        return self.env["helpdesk.ticket"].create(vals)

    def _assignees(self, count, method="sequential", **ctx):
        self.team.assign_method = method
        Ticket = self.env["helpdesk.ticket"].with_context(**ctx)
        return Ticket.browse(
            [
                Ticket.create(
                    {"name": f"T{i}", "description": "d", "team_id": self.team.id}
                ).id
                for i in range(count)
            ]
        ).user_id

    def test_01_archived_member_skipped(self):
        """H6: an archived member is never chosen, even when the ticket is
        created with archived records visible."""
        self.marta.active = False
        for method in ("sequential", "randomly", "balanced"):
            users = self._assignees(4, method=method, active_test=False)
            self.assertNotIn(self.marta, users, method)

    def test_02_portal_member_skipped(self):
        """H6: a member without an internal account is never chosen."""
        portal = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Cliente Ficticio",
                    "login": "cliente.assign",
                    "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
                }
            )
        )
        self.team.user_ids = [Command.set([portal.id, self.ana.id])]
        users = self._assignees(4)
        self.assertEqual(users, self.ana)

    def test_03_other_company_member_skipped(self):
        """Issue #298: a member who does not work in the ticket's company is
        never chosen."""
        self.marta.write(
            {
                "company_ids": [Command.set([self.other_company.id])],
                "company_id": self.other_company.id,
            }
        )
        for method in ("sequential", "randomly", "balanced"):
            users = self._assignees(4, method=method)
            self.assertNotIn(self.marta, users, method)
            self.assertEqual(users, self.ana | self.luis, method)

    def test_04_team_without_company(self):
        """Issue #298: on a team of no company, the ticket's company decides
        who may take it."""
        self.team.company_id = False
        self.luis.write(
            {
                "company_ids": [Command.set([self.other_company.id])],
                "company_id": self.other_company.id,
            }
        )
        self.team.assign_method = "sequential"
        tickets = self.env["helpdesk.ticket"]
        for _i in range(3):
            tickets |= self._ticket(company_id=self.other_company.id)
        self.assertEqual(tickets.user_id, self.luis)
        self.assertEqual(tickets.company_id, self.other_company)

    def test_05_unavailable_user_given_is_replaced(self):
        """Issue #298: on a team that assigns automatically, a user given at
        creation who may not take the ticket is replaced."""
        self.marta.write(
            {
                "company_ids": [Command.set([self.other_company.id])],
                "company_id": self.other_company.id,
            }
        )
        ticket = self._ticket(user_id=self.marta.id)
        self.assertIn(ticket.user_id, self.ana | self.luis)
        kept = self._ticket(user_id=self.luis.id)
        self.assertEqual(kept.user_id, self.luis)

    def test_06_nobody_available(self):
        """Issue #298: when nobody may take the ticket it stays unassigned;
        the team leader, not a member and with access to personal tickets
        only, gets an activity on it and can read it."""
        (self.ana | self.luis | self.marta).write(
            {
                "company_ids": [Command.set([self.other_company.id])],
                "company_id": self.other_company.id,
            }
        )
        ticket = self._ticket()
        self.assertFalse(ticket.user_id)
        activity = ticket.activity_ids
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.leader)
        self.assertEqual(activity.summary, "No team member available")
        as_leader = self.env["helpdesk.ticket"].with_user(self.leader)
        self.assertEqual(as_leader.search([("id", "=", ticket.id)]), ticket)
        self.assertEqual(ticket.with_user(self.leader).name, "Ticket ficticio")

    def test_07_nobody_available_no_leader(self):
        """Issue #298: without a team leader the ticket stays unassigned and
        nothing fails."""
        self.team.user_id = False
        self.team.user_ids = [Command.set([self.marta.id])]
        self.marta.active = False
        ticket = self._ticket()
        self.assertFalse(ticket.user_id)
        self.assertFalse(ticket.activity_ids)

    def test_08_turn_ignores_creator_rules(self):
        """Issue #298: the balance counts every open ticket, not only those
        the person creating the ticket may read."""
        creator = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Agente Ficticio",
                    "login": "agente.assign",
                    "group_ids": [
                        Command.link(
                            self.env.ref("helpdesk_mgmt.group_helpdesk_user_team").id
                        )
                    ],
                }
            )
        )
        self.team.write(
            {
                "user_ids": [Command.set([self.ana.id, self.luis.id, creator.id])],
                "assign_method": "manual",
            }
        )
        other_team = self.env["helpdesk.ticket.team"].create(
            {"name": "Otro Equipo", "user_ids": [Command.set([self.luis.id])]}
        )
        self._ticket(user_id=self.ana.id)
        for _i in range(2):
            self._ticket(team_id=other_team.id, user_id=self.luis.id)
        self._ticket(user_id=creator.id)
        self._ticket(user_id=creator.id)
        self.team.assign_method = "balanced"
        ticket = (
            self.env["helpdesk.ticket"]
            .with_user(creator)
            .create({"name": "Nuevo", "description": "d", "team_id": self.team.id})
        )
        self.assertEqual(ticket.user_id, self.ana)
