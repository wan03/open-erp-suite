# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R134, R141: the block «Código por WhatsApp».
    sign_workflow_whatsapp_gateway_id = fields.Many2one(
        related="company_id.sign_workflow_whatsapp_gateway_id", readonly=False
    )
    sign_workflow_whatsapp_template_id = fields.Many2one(
        related="company_id.sign_workflow_whatsapp_template_id", readonly=False
    )
    sign_workflow_whatsapp_email_fallback = fields.Boolean(
        related="company_id.sign_workflow_whatsapp_email_fallback", readonly=False
    )
