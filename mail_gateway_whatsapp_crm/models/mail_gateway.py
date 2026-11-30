# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    whatsapp_lead_team_id = fields.Many2one(
        "crm.team",
        string="Leads from new conversations",
        help="When set, a message that reaches no document creates a lead in this "
        "sales team, or goes to the open lead of its contact.",
    )
