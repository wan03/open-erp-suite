# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import hashlib

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import MANAGER_GROUP, PAYMENT_GROUPS_OR_PAYROLL, PAYROLL_GROUPS
from .payroll_payment_file import CANCEL_ANSWERS


class AccountPaymentOrder(models.Model):
    _inherit = "account.payment.order"

    payroll_order = fields.Boolean(
        readonly=True,
        help="Created by “Pay by bank” to pay the net pay of payslips. Set when "
        "the order is created and never changed.",
    )
    payroll_confirm_uid = fields.Many2one(
        "res.users", string="Confirmed by", readonly=True, copy=False
    )
    payroll_confirm_date = fields.Datetime(
        string="Confirmed on", readonly=True, copy=False
    )
    payroll_employee_count = fields.Integer(
        string="Number of employees",
        compute="_compute_payroll_employee_count",
        store=True,
        compute_sudo=True,
    )
    payroll_date_warning = fields.Char(
        string="Execution date warning", compute="_compute_payroll_date_warning"
    )
    payroll_cancel_answer = fields.Selection(
        CANCEL_ANSWERS,
        string="Was the file or order sent to the bank?",
        readonly=True,
        copy=False,
    )
    payroll_cancel_note = fields.Text(
        string="Cancellation note", readonly=True, copy=False
    )
    payroll_cancel_uid = fields.Many2one(
        "res.users", string="Cancelled by", readonly=True, copy=False
    )
    payroll_cancel_date = fields.Datetime(
        string="Cancelled on", readonly=True, copy=False
    )
    payroll_file_ids = fields.One2many(
        "payroll.payment.file",
        "order_id",
        string="Files generated",
        readonly=True,
        groups=PAYROLL_GROUPS,
    )
    payroll_hold_ids = fields.One2many(
        "payroll.payment.hold",
        "order_id",
        string="Held amounts",
        readonly=True,
        groups=PAYROLL_GROUPS,
    )

    @api.depends("payment_line_ids.partner_id")
    def _compute_payroll_employee_count(self):
        for order in self:
            order.payroll_employee_count = (
                len(order.payment_line_ids.partner_id) if order.payroll_order else 0
            )

    @api.depends("date_scheduled", "company_id", "payroll_order")
    def _compute_payroll_date_warning(self):
        for order in self:
            warning = False
            if order.payroll_order and order.date_scheduled:
                warning = order.company_id._payroll_date_warning(order.date_scheduled)
            order.payroll_date_warning = warning

    # Creation and the flag (R10, R15)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("payroll_order") for vals in vals_list) and not (
            self.env.su or self.env.user.has_group(PAYROLL_GROUPS)
        ):
            raise AccessError(
                self.env._("Only payroll users can create payroll orders.")
            )
        return super().create(vals_list)

    def write(self, vals):
        if "payroll_order" in vals and any(
            order.payroll_order != bool(vals["payroll_order"]) for order in self
        ):
            raise UserError(
                self.env._("Whether an order pays salaries is set when it is created.")
            )
        return super().write(vals)

    # Steps of a payroll order (R15, R19, R39)

    def _payroll_split(self):
        payroll = self.filtered("payroll_order")
        return payroll, self - payroll

    def _payroll_require(self, groups):
        """The user's right to act on payroll orders, checked before the step runs
        with elevated rights."""
        self.check_access("read")
        if not (self.env.su or self.env.user.has_groups(groups)):
            raise AccessError(
                self.env._("You are not allowed to do this on a payroll order.")
            )

    def _payroll_items(self):
        return self.sudo().payment_line_ids.move_line_id

    def _payroll_check_commitment(self):
        """R19 at confirmation, approval and file generation."""
        items = self._payroll_items()
        items._payroll_lock()
        items._payroll_check_commitment()

    def _payroll_check_supplier_lines(self):
        """R10, P-E4 at confirmation of a supplier order."""
        for line in self.sudo().payment_line_ids:
            if line.move_line_id.payroll_payslip_id:
                raise UserError(line._payroll_supplier_message())

    @api.model
    def _payroll_check_method(self, method_line):
        """R19: a payroll payment must post a journal entry when its order is
        uploaded, so that it is reconciled with the net-pay item and the amount
        is no longer available. Community posts one only when the method has
        an outstanding payments account."""
        if not method_line.sudo().payment_account_id:
            raise UserError(
                self.env._(
                    "The payment method %(method)s has no outstanding payments "
                    "account. A payroll payment must be posted when its order is "
                    "uploaded, so that the net pay it settles cannot be paid again.",
                    method=method_line.display_name,
                )
            )

    def draft2open(self):
        payroll, supplier = self._payroll_split()
        supplier._payroll_check_supplier_lines()
        if supplier:
            super(AccountPaymentOrder, supplier).draft2open()
        if payroll:
            payroll._payroll_require(PAYROLL_GROUPS)
            for order in payroll:
                self._payroll_check_method(order.payment_method_line_id)
            payroll.payment_line_ids._payroll_check_lines()
            payroll._payroll_check_commitment()
            super(AccountPaymentOrder, payroll.sudo()).draft2open()
            payroll.sudo().write(
                {
                    "payroll_confirm_uid": self.env.uid,
                    "payroll_confirm_date": fields.Datetime.now(),
                }
            )
        return True

    def open2generated(self):
        self.ensure_one()
        if not self.payroll_order:
            return super().open2generated()
        self._payroll_require(PAYROLL_GROUPS)
        self._payroll_before_generate()
        action = super(AccountPaymentOrder, self.sudo()).open2generated()
        self._payroll_record_file()
        return action

    def _payroll_record_file(self):
        """R25: keep a record of the file just generated."""
        order = self.sudo()
        content = order.payment_file_id.raw or b""
        order.env["payroll.payment.file"].create(
            {
                "order_id": order.id,
                "sequence": len(order.with_context(active_test=False).payroll_file_ids)
                + 1,
                "sha256": hashlib.sha256(content).hexdigest(),
                "size": len(content),
                "payment_count": len(order.payment_ids),
                "currency_id": order.company_currency_id.id,
                "total": order.total_company_currency,
                "user_id": self.env.uid,
                "date": fields.Datetime.now(),
            }
        )

    def action_payroll_generate(self):
        """R25: generating again after a cancellation first shows the earlier
        files of the order."""
        self.ensure_one()
        if not self.sudo().payroll_file_ids:
            return self.open2generated()
        self._payroll_require(PAYROLL_GROUPS)
        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.order.generate",
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Generate the file again"),
            "context": {"default_order_id": self.id},
        }

    def _payroll_before_generate(self):
        """Checks before the file of a payroll order is made (R19; R29 adds
        the approval)."""
        self._payroll_check_commitment()

    def generated2uploaded(self):
        self.ensure_one()
        if not self.payroll_order:
            return super().generated2uploaded()
        self._payroll_require(PAYMENT_GROUPS_OR_PAYROLL)
        # The payments reconcile with the net-pay items while the order is
        # still live; the residual falls by what the lines include (R19).
        return super(
            AccountPaymentOrder,
            self.sudo().with_context(payroll_reconcile_checked=True),
        ).generated2uploaded()

    def action_cancel(self):
        payroll, supplier = self._payroll_split()
        if supplier:
            super(AccountPaymentOrder, supplier).action_cancel()
        if payroll:
            payroll._payroll_require(PAYROLL_GROUPS)
            after_file = payroll.filtered(
                lambda order: order.state in ("generated", "uploaded")
            )
            if after_file and not self.env.context.get("payroll_cancel_answered"):
                after_file._payroll_check_cancel_right()
                raise UserError(
                    self.env._(
                        "Say what happened to the file at the bank before "
                        "cancelling the order."
                    )
                )
            super(AccountPaymentOrder, payroll.sudo()).action_cancel()
        return True

    def _payroll_check_cancel_right(self):
        """R23, P-E9."""
        if any(order.state == "uploaded" for order in self) and not (
            self.env.su or self.env.user.has_group(MANAGER_GROUP)
        ):
            raise UserError(
                self.env._(
                    "Only a payroll manager can cancel a payroll order already "
                    "uploaded to the bank."
                )
            )

    def action_payroll_cancel(self):
        """R23: cancel; after the file, ask first what happened at the bank."""
        self.ensure_one()
        self._payroll_require(PAYROLL_GROUPS)
        if self.state not in ("generated", "uploaded"):
            self.action_cancel()
            return False
        self._payroll_check_cancel_right()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.order.cancel",
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Cancel the payroll order"),
            "context": {"default_order_id": self.id},
        }

    def _payroll_cancel(self, answer, note):
        """R23, R24: cancel a payroll order whose file was generated, with the
        answer to “Was the file or order sent to the bank?”."""
        self.ensure_one()
        self._payroll_require(PAYROLL_GROUPS)
        if not self.payroll_order or self.state not in ("generated", "uploaded"):
            raise UserError(
                self.env._(
                    "Only a payroll order with a generated file needs an answer."
                )
            )
        self._payroll_check_cancel_right()
        if answer not in dict(CANCEL_ANSWERS):
            raise UserError(
                self.env._(
                    "Say what happened to the file at the bank before "
                    "cancelling the order."
                )
            )
        order = self.sudo()
        order.payment_line_ids.move_line_id._payroll_lock()
        if answer in ("sent", "unknown"):
            order._payroll_hold_lines()
        self.with_context(payroll_cancel_answered=True).action_cancel()
        order.write(
            {
                "payroll_cancel_answer": answer,
                "payroll_cancel_note": note or False,
                "payroll_cancel_uid": self.env.uid,
                "payroll_cancel_date": fields.Datetime.now(),
            }
        )
        last_file = order.payroll_file_ids.sorted("sequence")[-1:]
        last_file.cancel_answer = answer
        order.message_post(body=self._payroll_cancel_message(answer, note))
        return True

    def _payroll_cancel_message(self, answer, note):
        label = dict(
            self._fields["payroll_cancel_answer"]._description_selection(self.env)
        )[answer]
        if note:
            return self.env._(
                "Order cancelled. Sent to the bank: %(answer)s. Note: %(note)s",
                answer=label,
                note=note,
            )
        return self.env._(
            "Order cancelled. Sent to the bank: %(answer)s.", answer=label
        )

    def _payroll_hold_lines(self):
        """R24: each line's amount is held on its net-pay item, except lines
        whose payment the bank rejected (R26)."""
        values = []
        for line in self.payment_line_ids:
            if any(line.payment_ids.mapped("payroll_rejected")):
                continue
            values.append(
                {
                    "move_line_id": line.move_line_id.id,
                    "payslip_id": line.payroll_payslip_id.id,
                    "order_id": self.id,
                    "payment_line_id": line.id,
                    "partner_bank_id": line.partner_bank_id.id,
                    "company_id": self.company_id.id,
                    "currency_id": line.currency_id.id,
                    "amount": line.amount_currency,
                }
            )
        self.env["payroll.payment.hold"].sudo().create(values)

    def cancel2draft(self):
        payroll, supplier = self._payroll_split()
        if supplier:
            super(AccountPaymentOrder, supplier).cancel2draft()
        if payroll:
            payroll._payroll_require(PAYROLL_GROUPS)
            # R19, R25: the lines become live again; their amounts must still
            # be available (not held because the file may have been paid).
            lines = payroll.sudo().payment_line_ids
            lines.move_line_id._payroll_lock()
            lines.move_line_id._payroll_check_commitment(extra_lines=lines)
            payroll.sudo().write(
                {
                    "payroll_confirm_uid": False,
                    "payroll_confirm_date": False,
                    "payroll_cancel_answer": False,
                    "payroll_cancel_note": False,
                    "payroll_cancel_uid": False,
                    "payroll_cancel_date": False,
                }
            )
            super(AccountPaymentOrder, payroll.sudo()).cancel2draft()
        return True

    def _payroll_form_action(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payroll_payment_batch.action_payroll_payment_order"
        )
        form = self.env.ref("payroll_payment_batch.payroll_payment_order_view_form")
        action.update(
            {"res_id": self.id, "view_mode": "form", "views": [(form.id, "form")]}
        )
        return action
