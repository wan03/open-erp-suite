# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    contract_charge_retries = fields.Integer(
        related="company_id.contract_charge_retries", readonly=False
    )
    contract_charge_retry_days = fields.Integer(
        related="company_id.contract_charge_retry_days", readonly=False
    )
    contract_charge_stop_days = fields.Integer(
        related="company_id.contract_charge_stop_days", readonly=False
    )
    contract_charge_send_invoice = fields.Boolean(
        related="company_id.contract_charge_send_invoice", readonly=False
    )
