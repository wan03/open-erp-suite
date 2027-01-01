# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    show_in_website_form = fields.Boolean(
        string="Show in website form",
        help="Visitors of the website may send their tickets to this team. "
        "Teams without this option are never offered on the public form, and "
        "tickets sent to them from it get no team.",
    )

    def _website_form_allowed(self, company):
        """The teams of `self` that a ticket of the public form, in `company`,
        may be sent to."""
        return self.filtered(
            lambda team: team.active
            and team.show_in_website_form
            and (not team.company_id or team.company_id == company)
        )
