# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    contract_link_reminder_days_1 = fields.Integer(
        related="company_id.contract_link_reminder_days_1", readonly=False
    )
    contract_link_reminder_days_2 = fields.Integer(
        related="company_id.contract_link_reminder_days_2", readonly=False
    )
    contract_link_unpaid_days = fields.Integer(
        string="Consider the invoice unpaid after (days)",
        related="company_id.contract_link_unpaid_days",
        readonly=False,
    )
