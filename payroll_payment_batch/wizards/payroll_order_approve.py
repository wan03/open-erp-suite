# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class PayrollOrderApprove(models.TransientModel):
    """R33, R34: approving or rejecting a payroll order, with its changed-account
    list and no amounts."""

    _name = "payroll.order.approve"
    _description = "Approve a payroll order"

    order_id = fields.Many2one(
        "account.payment.order", required=True, readonly=True, ondelete="cascade"
    )
    change_ids = fields.Many2many(
        "payroll.order.account.change",
        string="Account changes",
        compute="_compute_change_ids",
    )
    needs_review = fields.Boolean(
        string="Changes to review", compute="_compute_change_ids"
    )
    reviewed = fields.Boolean(string="I reviewed the bank account changes")
    reason = fields.Text()

    @api.depends("order_id")
    def _compute_change_ids(self):
        for wizard in self:
            wizard.change_ids = wizard.order_id.payroll_change_ids
            wizard.needs_review = bool(wizard.change_ids)

    def action_approve(self):
        self.ensure_one()
        self.order_id._payroll_approve(reviewed=self.reviewed)
        return {"type": "ir.actions.act_window_close"}

    def action_reject(self):
        self.ensure_one()
        self.order_id._payroll_reject(self.reason)
        return {"type": "ir.actions.act_window_close"}
