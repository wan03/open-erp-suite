# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    payroll_approver_distinct = fields.Boolean(
        related="company_id.payroll_approver_distinct", readonly=False
    )
    payroll_total_threshold = fields.Integer(
        related="company_id.payroll_total_threshold", readonly=False
    )
