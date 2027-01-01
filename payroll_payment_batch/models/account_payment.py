# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import AccessError, UserError

from .common import PAYROLL_GROUPS


class AccountPayment(models.Model):
    _inherit = "account.payment"

    # Odoo's point_of_sale looks a module up in this compute, which only
    # administrators may read: without this, an accountant could not open an order
    # with payments when the point of sale is installed.
    available_payment_method_line_ids = fields.Many2many(compute_sudo=True)

    payroll_hold_id = fields.Many2one(
        "payroll.payment.hold",
        string="Held amount confirmed paid",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    payroll_rejected = fields.Boolean(
        string="Rejected by the bank", readonly=True, copy=False
    )
    payroll_reject_reason = fields.Text(
        string="Rejection reason", readonly=True, copy=False
    )
    payroll_reject_uid = fields.Many2one(
        "res.users", string="Rejection marked by", readonly=True, copy=False
    )
    payroll_reject_date = fields.Datetime(
        string="Rejection marked on", readonly=True, copy=False
    )

    def action_payroll_open_reject(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.payment.reject",
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Payment rejected by the bank"),
            "context": {"default_payment_id": self.id},
        }

    def action_payroll_reject(self, reason=None):
        """R26: the bank rejected this payment of an uploaded payroll order. It
        is unreconciled and cancelled, so the net pay is owed again."""
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(PAYROLL_GROUPS)):
            raise AccessError(
                self.env._("Only payroll users can mark a salary payment rejected.")
            )
        self.check_access("read")
        payment = self.sudo()
        order = payment.payment_order_id
        if (
            not order.payroll_order
            or order.state != "uploaded"
            or payment.payroll_rejected
            or payment.state not in ("in_process", "paid")
        ):
            raise UserError(
                self.env._(
                    "Only a posted payment of an uploaded payroll order can be "
                    "marked as rejected by the bank."
                )
            )
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason for the rejection."))
        payment.payment_line_ids.move_line_id._payroll_lock()
        # Cancelling a posted payment cancels its entry and removes its
        # reconciliations; the entry keeps its number.
        payment.action_cancel()
        payment.write(
            {
                "payroll_rejected": True,
                "payroll_reject_reason": reason.strip(),
                "payroll_reject_uid": self.env.uid,
                "payroll_reject_date": fields.Datetime.now(),
            }
        )
        slips = payment.payment_line_ids.payroll_payslip_id
        order.message_post(
            body=self.env._(
                "Payment rejected by the bank: %(employees)s, account %(account)s. "
                "Reason: %(reason)s",
                employees=", ".join(slips.employee_id.mapped("name")),
                account=payment.partner_bank_id.acc_number or "",
                reason=reason.strip(),
            )
        )
        slips._payroll_refresh_paid()
        return True
