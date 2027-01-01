# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    charge_reminder_channel = fields.Selection(
        related="company_id.charge_reminder_channel", readonly=False
    )
    charge_reminder_whatsapp_template_id = fields.Many2one(
        related="company_id.charge_reminder_whatsapp_template_id", readonly=False
    )
