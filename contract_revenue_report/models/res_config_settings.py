# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R12, R49: account managers only.
    contract_revenue_freeze_date = fields.Date(
        related="company_id.contract_revenue_freeze_date",
        readonly=False,
        groups="account.group_account_manager",
    )
