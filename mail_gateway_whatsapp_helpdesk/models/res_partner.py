# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    # R53
    whatsapp_auto_created = fields.Boolean(
        string="Created by WhatsApp",
        readonly=True,
        copy=False,
        help="Created when an unknown number wrote to a support number.",
    )
    # R55
    whatsapp_auto_created_date = fields.Datetime(
        string="Created by WhatsApp on", readonly=True, copy=False
    )
