# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sign_workflow_sale_company_signs = fields.Boolean(
        related="company_id.sign_workflow_sale_company_signs", readonly=False
    )
    sign_workflow_sale_confirm = fields.Boolean(
        related="company_id.sign_workflow_sale_confirm", readonly=False
    )
