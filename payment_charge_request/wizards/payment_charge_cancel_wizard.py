# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PaymentChargeCancelWizard(models.TransientModel):
    """R80: "Cancel" asks an optional reason."""

    _name = "payment.charge.cancel.wizard"
    _description = "Cancel a charge"

    charge_id = fields.Many2one("payment.charge.request", required=True, readonly=True)
    reason = fields.Char()

    def action_confirm(self):
        self.ensure_one()
        self.charge_id.action_cancel(self.reason)
        return {"type": "ir.actions.act_window_close"}
