# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    # R1
    whatsapp_route = fields.Selection(
        selection_add=[("support", "Create or continue a ticket")],
        ondelete={"support": "set default"},
    )
    # R2-R4: a gateway serves one support team; a team may serve several
    whatsapp_ticket_team_id = fields.Many2one(
        "helpdesk.ticket.team",
        string="Support team",
        help="With the route that creates tickets, a message that reaches no "
        "document goes to its contact's open ticket in this team, reopens a "
        "recently closed one or creates a ticket. With another route it only "
        "serves the /soporte command.",
    )
    # R23
    whatsapp_reopen_days = fields.Integer(
        string="Reopen tickets closed less than (days) ago",
        default=7,
        help="A customer message reopens the contact's last ticket closed within "
        "this many days. 0 never reopens.",
    )
    whatsapp_reopen_stage_id = fields.Many2one(
        "helpdesk.ticket.stage",
        string="Stage when reopened",
        domain="[('closed', '=', False)]",
        help="Empty: the first open stage of the support team.",
    )

    @api.constrains("whatsapp_route", "whatsapp_ticket_team_id")
    def _check_whatsapp_ticket_team(self):
        """R2: the support route needs a support team. R3: the team is of the
        gateway's company, or of none."""
        for gateway in self:
            team = gateway.whatsapp_ticket_team_id
            if gateway.whatsapp_route == "support" and not team:
                raise ValidationError(
                    self.env._(
                        "Choose the support team that receives the tickets of "
                        "this number."
                    )
                )
            if team.company_id and team.company_id != gateway.company_id:
                raise ValidationError(
                    self.env._(
                        "The support team must belong to the same company as "
                        "the WhatsApp number."
                    )
                )

    @api.constrains("whatsapp_reopen_days")
    def _check_whatsapp_reopen_days(self):
        if any(gateway.whatsapp_reopen_days < 0 for gateway in self):
            raise ValidationError(
                self.env._("The number of days to reopen cannot be negative.")
            )

    @api.constrains("whatsapp_reopen_stage_id")
    def _check_whatsapp_reopen_stage(self):
        if any(gateway.whatsapp_reopen_stage_id.closed for gateway in self):
            raise ValidationError(
                self.env._("The stage of reopened tickets must be an open stage.")
            )
