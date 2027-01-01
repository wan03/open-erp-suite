# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    rental_late_fee_policy_id = fields.Many2one(
        related="company_id.rental_late_fee_policy_id", readonly=False
    )
    rental_reminder_show_estimate = fields.Boolean(
        related="company_id.rental_reminder_show_estimate", readonly=False
    )
