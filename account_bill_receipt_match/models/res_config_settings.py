# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    receipt_match_tolerance = fields.Float(
        related="company_id.receipt_match_tolerance",
        readonly=False,
    )
    receipt_match_check_service = fields.Boolean(
        related="company_id.receipt_match_check_service",
        readonly=False,
    )
