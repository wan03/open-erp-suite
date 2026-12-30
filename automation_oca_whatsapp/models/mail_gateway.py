# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

STEP_CONTEXT_KEY = "automation_whatsapp_step"


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    # R89 (Q13)
    whatsapp_automation_rate = fields.Integer(
        string="Automation messages per minute",
        default=60,
        help="The automation send job hands at most this many messages of this "
        "gateway to Meta in any 60 seconds.",
    )
    whatsapp_automation_daily_limit = fields.Integer(
        string="New recipients per 24 hours",
        default=250,
        help="Automation messages reach at most this many different people whose "
        "service window is closed in any 24 hours; the others wait in the queue. "
        "250 is Meta's starting messaging limit. 0 means no limit.",
    )

    @api.constrains("whatsapp_automation_rate", "whatsapp_automation_daily_limit")
    def _check_whatsapp_automation_pacing(self):
        for gateway in self:
            if gateway.whatsapp_automation_rate < 1:
                raise ValidationError(
                    self.env._("The automation messages per minute must be at least 1.")
                )
            if gateway.whatsapp_automation_daily_limit < 0:
                raise ValidationError(
                    self.env._("The new recipients per 24 hours cannot be negative.")
                )

    @api.model
    @api.readonly
    def web_name_search(
        self, name, specification, domain=None, operator="ilike", limit=100
    ):
        """R5: automation managers cannot read gateways (OCA: administrators
        only) but choose the gateway of a WhatsApp step, among the WhatsApp
        gateways of their companies."""
        if not (
            self.env.context.get(STEP_CONTEXT_KEY)
            and self.env.user.has_group("automation_oca.group_automation_manager")
            and not self.has_access("read")
        ):
            return super().web_name_search(
                name, specification, domain=domain, operator=operator, limit=limit
            )
        # sudo: only the names of the WhatsApp gateways of the user's companies
        allowed = self.sudo().search(
            [
                ("gateway_type", "=", "whatsapp"),
                ("company_id", "in", self.env.companies.ids + [False]),
            ]
        )
        domain = Domain.AND([domain or [], [("id", "in", allowed.ids)]])
        pairs = self.sudo().name_search(name, domain, operator, limit)
        return [
            {"id": gateway_id, "display_name": label, "__formatted_display_name": label}
            for gateway_id, label in pairs
        ]
