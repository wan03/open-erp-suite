# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import AccessError, UserError

from .common import MANAGER_GROUP


class PayrollPaymentHold(models.Model):
    """R24: an amount of a cancelled payroll order that the bank may have paid.
    It is not available (R19) until a payroll manager releases it or confirms
    it paid."""

    _name = "payroll.payment.hold"
    _description = "Held salary payment"
    _order = "id desc"
    _rec_name = "payslip_id"

    move_line_id = fields.Many2one(
        "account.move.line",
        string="Net-pay item",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    payslip_id = fields.Many2one(
        "hr.payslip", required=True, readonly=True, index=True, ondelete="restrict"
    )
    employee_id = fields.Many2one(related="payslip_id.employee_id")
    order_id = fields.Many2one(
        "account.payment.order",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    payment_line_id = fields.Many2one(
        "account.payment.line", string="Order line", readonly=True
    )
    partner_bank_id = fields.Many2one(
        "res.partner.bank", string="Salary account", readonly=True
    )
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    amount = fields.Monetary(required=True, readonly=True)
    state = fields.Selection(
        [("held", "Held"), ("released", "Released"), ("paid", "Confirmed paid")],
        default="held",
        required=True,
        readonly=True,
    )
    reason = fields.Text(readonly=True)
    resolve_uid = fields.Many2one("res.users", string="Resolved by", readonly=True)
    resolve_date = fields.Datetime(string="Resolved on", readonly=True)
    payment_id = fields.Many2one("account.payment", readonly=True)

    def _payroll_resolve_check(self, reason):
        if not (self.env.su or self.env.user.has_group(MANAGER_GROUP)):
            raise AccessError(
                self.env._("Only a payroll manager can resolve a held amount.")
            )
        self.check_access("read")
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason for this decision."))
        holds = self.sudo()
        holds.move_line_id._payroll_lock()
        holds.invalidate_recordset(["state"])
        if any(hold.state != "held" for hold in holds):
            raise UserError(self.env._("This held amount has already been resolved."))
        return holds

    def _payroll_resolved_values(self, state, reason):
        return {
            "state": state,
            "reason": reason.strip(),
            "resolve_uid": self.env.uid,
            "resolve_date": fields.Datetime.now(),
        }

    def action_release(self, reason=None):
        """R24 “Release”: the bank did not pay it; it becomes available again."""
        holds = self._payroll_resolve_check(reason)
        holds.write(self._payroll_resolved_values("released", reason))
        for hold in holds:
            hold.order_id.message_post(body=hold._payroll_message("released"))
        return True

    def action_confirm_paid(self, reason=None):
        """R24 “Confirm paid”: the bank paid it; a payment is posted as the order
        would have posted it and reconciled with the net-pay item."""
        holds = self._payroll_resolve_check(reason)
        for hold in holds:
            payment = hold._payroll_create_payment()
            hold.write(
                dict(
                    self._payroll_resolved_values("paid", reason),
                    payment_id=payment.id,
                )
            )
            hold.order_id.message_post(body=hold._payroll_message("paid"))
        return True

    def _payroll_open_resolve(self, resolution):
        if not (self.env.su or self.env.user.has_group(MANAGER_GROUP)):
            raise AccessError(
                self.env._("Only a payroll manager can resolve a held amount.")
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.hold.resolve",
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Resolve held amounts"),
            "context": {
                "default_hold_ids": [fields.Command.set(self.ids)],
                "default_resolution": resolution,
            },
        }

    def action_open_release(self):
        return self._payroll_open_resolve("release")

    def action_open_confirm_paid(self):
        return self._payroll_open_resolve("paid")

    def _payroll_create_payment(self):
        self.ensure_one()
        order = self.order_id
        item = self.move_line_id
        line = self.payment_line_id
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": item.partner_id.id,
                "destination_account_id": item.account_id.id,
                "company_id": self.company_id.id,
                "amount": self.amount,
                "currency_id": self.currency_id.id,
                "date": order.date_scheduled or line.date,
                "journal_id": order.journal_id.id,
                "payment_method_line_id": order.payment_method_line_id.id,
                "partner_bank_id": self.partner_bank_id.id,
                "memo": order.name,
                "payment_reference": line.communication,
                "payroll_hold_id": self.id,
            }
        )
        payment.action_post()
        to_reconcile = item | payment.move_id.line_ids.filtered(
            lambda move_line: move_line.account_id == item.account_id
        )
        # The hold is resolved right after: the residual falls by what it held.
        to_reconcile.with_context(payroll_reconcile_checked=True).reconcile()
        return payment

    def _payroll_message(self, state):
        """Chatter text of a resolution, without the amount."""
        self.ensure_one()
        slip = self.payslip_id
        if state == "released":
            text = self.env._(
                "Held payment of payslip %(number)s (%(employee)s) released by "
                "%(user)s: %(reason)s",
                number=slip.number or slip.name,
                employee=slip.employee_id.name,
                user=self.env.user.name,
                reason=self.reason,
            )
        else:
            text = self.env._(
                "Held payment of payslip %(number)s (%(employee)s) confirmed paid "
                "by %(user)s: %(reason)s",
                number=slip.number or slip.name,
                employee=slip.employee_id.name,
                user=self.env.user.name,
                reason=self.reason,
            )
        return text
