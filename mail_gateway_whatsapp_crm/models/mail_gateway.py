# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    # S1-R2 (specs/mail_gateway_whatsapp_helpdesk.md)
    whatsapp_route = fields.Selection(
        selection_add=[("sales", "Create or continue a lead")],
        ondelete={"sales": "set default"},
    )
    whatsapp_lead_team_id = fields.Many2one(
        "crm.team",
        string="Leads from new conversations",
        help="With the route that creates leads, a message that reaches no "
        "document creates a lead in this sales team, or goes to the open lead of "
        "its contact. With another route it only serves the /ventas command.",
    )

    @api.constrains("whatsapp_route", "whatsapp_lead_team_id")
    def _check_whatsapp_lead_team(self):
        """S1-R2: the sales route needs a lead team."""
        for gateway in self:
            if gateway.whatsapp_route == "sales" and not gateway.whatsapp_lead_team_id:
                raise ValidationError(
                    self.env._(
                        "Choose the sales team that receives the leads of this number."
                    )
                )
