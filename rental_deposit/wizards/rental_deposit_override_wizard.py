# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class RentalDepositOverrideWizard(models.TransientModel):
    """R88: "Authorise without deposit", with its reason."""

    _name = "rental.deposit.override.wizard"
    _description = "Authorise a handover without deposit"

    order_id = fields.Many2one("sale.order", required=True, readonly=True)
    reason = fields.Char(required=True)

    def action_confirm(self):
        self.ensure_one()
        self.order_id._rental_deposit_override(self.reason)
        return {"type": "ir.actions.act_window_close"}
