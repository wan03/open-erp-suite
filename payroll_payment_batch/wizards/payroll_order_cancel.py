# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

from ..models.payroll_payment_file import CANCEL_ANSWERS


class PayrollOrderCancel(models.TransientModel):
    """R23: the question asked before cancelling a payroll order after its file
    was generated."""

    _name = "payroll.order.cancel"
    _description = "Cancel a payroll order after its file"

    order_id = fields.Many2one(
        "account.payment.order", required=True, readonly=True, ondelete="cascade"
    )
    answer = fields.Selection(
        CANCEL_ANSWERS, string="Was the file or order sent to the bank?"
    )
    note = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        self.order_id._payroll_cancel(self.answer, self.note)
        return {"type": "ir.actions.act_window_close"}
