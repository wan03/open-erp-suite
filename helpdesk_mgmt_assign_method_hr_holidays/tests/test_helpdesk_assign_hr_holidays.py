# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V3 (feature H6) and issue #298: new tickets never go to someone on
leave; when everyone is away the ticket stays unassigned and the team leader
sees it."""

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestHelpdeskTicketAssignHolidays(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.user_1 = Users.create({"name": "Ana Ficticia", "login": "ana.leave"})
        cls.user_2 = Users.create({"name": "Luis Ficticio", "login": "luis.leave"})
        cls.leader = Users.create(
            {
                "name": "Jefa Ficticia",
                "login": "jefa.leave",
                "group_ids": [
                    Command.link(
                        cls.env.ref("helpdesk_mgmt.group_helpdesk_user_own").id
                    )
                ],
            }
        )
        Employee = cls.env["hr.employee"]
        cls.employee_1 = Employee.create(
            {"name": "Ana Ficticia", "user_id": cls.user_1.id}
        )
        cls.employee_2 = Employee.create(
            {"name": "Luis Ficticio", "user_id": cls.user_2.id}
        )
        cls.team = cls.env["helpdesk.ticket.team"].create(
            {
                "name": "Equipo Ficticio",
                "user_id": cls.leader.id,
                "user_ids": [Command.set([cls.user_1.id, cls.user_2.id])],
                "assign_method": "balanced",
            }
        )
        cls.leave_type = cls.env["hr.leave.type"].create(
            {
                "name": "Vacaciones Ficticias",
                "time_type": "leave",
                "requires_allocation": False,
                "leave_validation_type": "no_validation",
            }
        )

    def _leave(self, employee, start_in_days=-3, end_in_days=3):
        today = fields.Date.context_today(self.env.user)
        leave = self.env["hr.leave"].create(
            {
                "name": "Vacaciones",
                "employee_id": employee.id,
                "holiday_status_id": self.leave_type.id,
                "request_date_from": today + timedelta(days=start_in_days),
                "request_date_to": today + timedelta(days=end_in_days),
            }
        )
        self.assertEqual(leave.state, "validate")
        return leave

    def _create_ticket(self, **extra):
        vals = {
            "name": "Test Ticket",
            "description": "Test description",
            "team_id": self.team.id,
            **extra,
        }
        return self.env["helpdesk.ticket"].create(vals)

    def test_users_on_leave_not_assigned(self):
        """H6: a member whose validated leave covers the present moment is
        not chosen, though the balance would pick them."""
        self._create_ticket(user_id=self.user_2.id)
        self._leave(self.employee_1)
        self.assertEqual(self.team._get_available_users(), self.user_2)
        ticket_2 = self._create_ticket()
        self.assertEqual(ticket_2.user_id, self.user_2)

    def test_future_leave_does_not_count(self):
        """H6: a leave that has not started yet does not make anyone
        unavailable now."""
        self._create_ticket(user_id=self.user_2.id)
        self._leave(self.employee_1, start_in_days=10, end_in_days=12)
        self.assertEqual(self._create_ticket().user_id, self.user_1)

    def test_option_assigns_users_on_leave(self):
        """H6: the team option lets people on leave receive tickets."""
        self.team.assign_tickets_to_users_on_leave = True
        self._create_ticket(user_id=self.user_2.id)
        self._leave(self.employee_1)
        self.assertEqual(self._create_ticket().user_id, self.user_1)

    def test_leave_in_another_company(self):
        """Issue #298: a person on leave is away whichever of their companies
        records the leave."""
        other = self.env["res.company"].create({"name": "Otra Empresa Ficticia"})
        self.user_1.company_ids = [Command.link(other.id)]
        self.employee_1.active = False
        other_employee = self.env["hr.employee"].create(
            {"name": "Ana Ficticia", "user_id": self.user_1.id, "company_id": other.id}
        )
        self._create_ticket(user_id=self.user_2.id)
        self._leave(other_employee)
        self.assertEqual(self._create_ticket().user_id, self.user_2)

    def test_everyone_on_leave(self):
        """Issue #298: when every member is on leave the ticket stays
        unassigned, and the team leader gets an activity and can read it."""
        self._leave(self.employee_1)
        self._leave(self.employee_2)
        ticket = self._create_ticket()
        self.assertFalse(ticket.user_id)
        self.assertEqual(ticket.activity_ids.user_id, self.leader)
        as_leader = self.env["helpdesk.ticket"].with_user(self.leader)
        self.assertEqual(as_leader.search([("id", "=", ticket.id)]), ticket)
