# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import hmac

LIMIT_PARAM = "website_helpdesk_mgmt.max_tickets_per_hour"
DEFAULT_LIMIT = 5


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    @api.model
    def website_form_input_filter(self, request, values):
        """Called by the website form controller before the ticket is created
        (as superuser). Refuses a visitor over the hourly limit, and keeps a
        team or category only if the public form may use it."""
        self._website_form_check_limit(request)
        values = dict(values)
        company = request.website.company_id
        values["company_id"] = company.id
        if values.get("team_id"):
            team = self.env["helpdesk.ticket.team"].sudo().browse(values["team_id"])
            if not team.exists()._website_form_allowed(company):
                values.pop("team_id")
        if values.get("category_id"):
            category = (
                self.env["helpdesk.ticket.category"]
                .sudo()
                .browse(values["category_id"])
                .exists()
            )
            if not (
                category.active
                and category.show_in_portal
                and (not category.company_id or category.company_id == company)
            ):
                values.pop("category_id")
        return values

    @api.model
    def _website_form_visitor_key(self, request):
        address = request.httprequest.remote_addr or ""
        return hmac(self.env(su=True), "website_helpdesk_mgmt-visitor", address)

    @api.model
    def _website_form_check_limit(self, request):
        """Each visitor (by network address) may send a limited number of
        tickets per hour. 0 or a negative number means no limit."""
        param = self.env["ir.config_parameter"].sudo().get_param(LIMIT_PARAM)
        try:
            limit = int(param) if param not in (None, False, "") else DEFAULT_LIMIT
        except ValueError:
            limit = DEFAULT_LIMIT
        if limit <= 0:
            return
        # Another module may prepare the same form twice in one request, as
        # website_crm does: count it once.
        if getattr(request, "_website_helpdesk_counted", False):
            return
        key = self._website_form_visitor_key(request)
        submissions = self.env["website.helpdesk.submission"].sudo()
        sent = submissions.search_count(
            [
                ("visitor_key", "=", key),
                ("submitted_at", ">=", fields.Datetime.now() - timedelta(hours=1)),
            ]
        )
        if sent >= limit:
            raise UserError(
                self.env._(
                    "You have sent too many requests in a short time. "
                    "Please try again later."
                )
            )
        submissions.create({"visitor_key": key})
        request._website_helpdesk_counted = True
