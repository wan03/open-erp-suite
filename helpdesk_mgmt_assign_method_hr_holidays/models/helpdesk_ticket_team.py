# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    assign_tickets_to_users_on_leave = fields.Boolean(
        string="Assign tickets to users on leave",
        help="If checked, users with a validated leave covering the current day "
        "can still be auto-assigned to tickets.",
    )

    def _get_available_users(self, company=None):
        res = super()._get_available_users(company)
        if not res or self.assign_tickets_to_users_on_leave:
            return res
        return res - self._get_users_on_leave(res)

    def _get_users_on_leave(self, users):
        """The users of `users` whose employee, in any company, has a
        validated time off covering the present moment. Since 19.0 users have
        no absence field of their own: it is read on their employees."""
        employees = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search([("user_id", "in", users.ids)])
        )
        # `is_absent` is computed without dependencies: a value read earlier in
        # the same transaction would survive a leave validated since.
        employees.invalidate_recordset(["is_absent"])
        return employees.filtered("is_absent").user_id
