# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    charge_auto_invoice_warning = fields.Boolean(
        compute="_compute_charge_auto_invoice_warning"
    )

    @api.depends("automatic_invoice", "charge_invoice_policy")
    def _compute_charge_auto_invoice_warning(self):
        """R61: Community's automatic invoicing wins for orders."""
        for settings in self:
            settings.charge_auto_invoice_warning = bool(
                settings.automatic_invoice
                and settings.charge_invoice_policy != "auto_post"
            )
