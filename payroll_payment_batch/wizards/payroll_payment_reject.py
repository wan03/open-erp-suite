# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class PayrollPaymentReject(models.TransientModel):
    """R26: the reason asked when a salary payment is marked rejected."""

    _name = "payroll.payment.reject"
    _description = "Salary payment rejected by the bank"

    payment_id = fields.Many2one(
        "account.payment", required=True, readonly=True, ondelete="cascade"
    )
    reason = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        self.payment_id.action_payroll_reject(self.reason)
        return {"type": "ir.actions.act_window_close"}
