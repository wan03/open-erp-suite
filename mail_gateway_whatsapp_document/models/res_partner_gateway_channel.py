# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResPartnerGatewayChannel(models.Model):
    _inherit = "res.partner.gateway.channel"

    whatsapp_user_id = fields.Char(string="WhatsApp BSUID", index=True, readonly=True)
