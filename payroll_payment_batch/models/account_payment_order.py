# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import (
    APPROVER_GROUP,
    MANAGER_GROUP,
    PAYMENT_GROUPS_OR_PAYROLL,
    PAYROLL_GROUPS,
)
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
    payroll_approval_state = fields.Selection(
        [
            ("to_approve", "To approve"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Approval",
        readonly=True,
        copy=False,
    )
    payroll_approve_uid = fields.Many2one(
        "res.users", string="Approved by", readonly=True, copy=False
    )
    payroll_approve_date = fields.Datetime(
        string="Approved on", readonly=True, copy=False
    )
    payroll_approve_change_count = fields.Integer(
        string="Account changes at approval", readonly=True, copy=False
    )
    payroll_approve_reviewed = fields.Boolean(
        string="Account changes reviewed", readonly=True, copy=False
    )
    payroll_approve_fingerprint = fields.Char(
        string="Approval fingerprint", readonly=True, copy=False
    )
    payroll_reject_reason = fields.Text(
        string="Rejection reason", readonly=True, copy=False
    )
    payroll_reject_uid = fields.Many2one(
        "res.users", string="Rejected by", readonly=True, copy=False
    )
    payroll_reject_date = fields.Datetime(
        string="Rejected on", readonly=True, copy=False
    )
    payroll_change_ids = fields.One2many(
        "payroll.order.account.change",
        "order_id",
        string="Account changes",
        readonly=True,
    )
    payroll_upload_date = fields.Datetime(
        string="Uploaded on (moment)", readonly=True, copy=False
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
                dict(
                    self._payroll_approval_reset(),
                    payroll_approval_state="to_approve",
                    payroll_confirm_uid=self.env.uid,
                    payroll_confirm_date=fields.Datetime.now(),
                )
            )
            payroll._payroll_refresh_changes()
        return True

    # Approval (R29-R35)

    @api.model
    def _payroll_approval_reset(self):
        return {
            "payroll_approval_state": False,
            "payroll_approve_uid": False,
            "payroll_approve_date": False,
            "payroll_approve_change_count": 0,
            "payroll_approve_reviewed": False,
            "payroll_approve_fingerprint": False,
        }

    def _payroll_fingerprint(self):
        """R34: SHA-256 of the lines sorted by net-pay item, each as (net-pay item
        id, account id, sanitised number, bank id, holder name, amount in
        cents)."""
        self.ensure_one()
        rows = []
        for line in self.sudo().payment_line_ids:
            account = line.partner_bank_id
            rows.append(
                [
                    line.move_line_id.id,
                    account.id,
                    account.sanitized_acc_number or "",
                    account.bank_id.id or 0,
                    account.acc_holder_name or "",
                    round(line.amount_currency * 100),
                ]
            )
        rows.sort()
        return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

    def _payroll_is_approved(self):
        self.ensure_one()
        return (
            self.payroll_approval_state == "approved"
            and self.payroll_approve_fingerprint == self._payroll_fingerprint()
        )

    def _payroll_last_paid_lines(self, employee):
        """R32: the lines of the most recent uploaded payroll order of the same
        company that paid the employee, leaving out payments the bank rejected
        (R26)."""
        self.ensure_one()
        lines = (
            self.env["account.payment.line"]
            .sudo()
            .search(
                [
                    ("payroll_order", "=", True),
                    ("order_id.state", "=", "uploaded"),
                    ("order_id.company_id", "=", self.company_id.id),
                    ("order_id", "!=", self.id),
                    ("payroll_payslip_id.employee_id", "=", employee.id),
                ]
            )
        )
        lines = lines.filtered(
            lambda line: not any(line.payment_ids.mapped("payroll_rejected"))
        )
        if not lines:
            return lines
        last = max(
            lines.order_id,
            key=lambda order: (
                order.payroll_upload_date
                or fields.Datetime.to_datetime(order.date_uploaded),
                order.id,
            ),
        )
        return lines.filtered(lambda line: line.order_id == last)

    def _payroll_account_changes(self):
        """R32, R33: the rows of the changed-account list, with no amounts."""
        self.ensure_one()
        order = self.sudo()
        rows = []
        seen = set()
        lines = order.payment_line_ids.sorted(
            lambda line: (line.payroll_payslip_id.employee_id.name or "", line.id)
        )
        for line in lines:
            employee = line.payroll_payslip_id.employee_id
            account = line.partner_bank_id
            if (employee, account) in seen:
                continue
            seen.add((employee, account))
            last_lines = order._payroll_last_paid_lines(employee)
            previous = None
            show_trust = True
            if not last_lines:
                kind = "first"
            elif account not in last_lines.partner_bank_id:
                kind = "other"
                current = lines.filtered(
                    lambda other, employee=employee: (
                        other.payroll_payslip_id.employee_id == employee
                    )
                ).partner_bank_id
                previous = (
                    last_lines.filtered(
                        lambda other, current=current: (
                            other.partner_bank_id not in current
                        )
                    )
                    or last_lines
                )
            else:
                previous = last_lines.filtered(
                    lambda other, account=account: other.partner_bank_id == account
                )[:1]
                if not previous.payroll_snapshot_number or (
                    previous.payroll_snapshot_number,
                    previous.payroll_snapshot_bank_id,
                    previous.payroll_snapshot_holder or "",
                ) == (
                    account.sanitized_acc_number,
                    account.bank_id,
                    account.acc_holder_name or "",
                ):
                    continue
                kind = "modified"
                # R33: trust is shown when given after the last paid order.
                upload = previous.order_id.payroll_upload_date
                show_trust = bool(
                    account.payroll_trust_date
                    and (not upload or account.payroll_trust_date > upload)
                )
            values = {
                "order_id": order.id,
                "sequence": len(rows) + 1,
                "employee_name": employee.name,
                "kind": kind,
                "bank_name": account.bank_id.name or False,
                "account_masked": account._payroll_masked(),
                "edit_kind": account.payroll_edit_kind or "created",
                "edit_uid": (account.payroll_edit_uid or account.create_uid).id,
                "edit_date": account.payroll_edit_date or account.create_date,
            }
            if previous:
                values["previous_masked"] = ", ".join(
                    other.partner_bank_id._payroll_masked(
                        other.payroll_snapshot_number or None
                    )
                    for other in previous
                )
                values["previous_bank_name"] = ", ".join(
                    (
                        other.payroll_snapshot_bank_id or other.partner_bank_id.bank_id
                    ).name
                    or ""
                    for other in previous
                )
            if account.allow_out_payment and show_trust:
                values["trust_uid"] = account.payroll_trust_uid.id
                values["trust_date"] = account.payroll_trust_date
            rows.append(values)
        return rows

    def _payroll_refresh_changes(self):
        for order in self.sudo():
            order.payroll_change_ids.unlink()
            order.env["payroll.order.account.change"].create(
                order._payroll_account_changes()
            )

    def _payroll_check_approver(self):
        """R29, R30, P-E6."""
        for order in self:
            distinct = order.company_id.payroll_approver_distinct
            if not (self.env.su or self.env.user.has_group(APPROVER_GROUP)) or (
                distinct and order.payroll_confirm_uid.id == self.env.uid
            ):
                raise UserError(
                    self.env._(
                        "This order must be approved by a person other than the one "
                        "who confirmed it, with the permission “Approve payroll "
                        "payments”."
                    )
                )

    def _payroll_check_to_approve(self):
        for order in self:
            # A generated order waits again when an account changed (R35).
            if (
                not order.payroll_order
                or order.state not in ("open", "generated")
                or order.payroll_approval_state != "to_approve"
            ):
                raise UserError(
                    self.env._("Only a confirmed payroll order waits for approval.")
                )

    def action_payroll_open_approval(self):
        """R33: the approval dialog, with the changed-account list."""
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(APPROVER_GROUP)):
            raise AccessError(
                self.env._("Only approvers of payroll payments can do this.")
            )
        self.check_access("read")
        self._payroll_check_to_approve()
        self._payroll_refresh_changes()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payroll.order.approve",
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Approve the payroll order"),
            "context": {"default_order_id": self.id},
        }

    def _payroll_approve(self, reviewed=False):
        """R29, R30, R34."""
        self.ensure_one()
        self.check_access("read")
        self._payroll_check_approver()
        self._payroll_check_to_approve()
        order = self.sudo()
        order._payroll_check_commitment()
        order._payroll_refresh_changes()
        count = len(order.payroll_change_ids)
        if count and not reviewed:
            raise UserError(
                self.env._(
                    "Tick “I reviewed the bank account changes” before approving."
                )
            )
        order.write(
            {
                "payroll_approval_state": "approved",
                "payroll_approve_uid": self.env.uid,
                "payroll_approve_date": fields.Datetime.now(),
                "payroll_approve_change_count": count,
                "payroll_approve_reviewed": bool(reviewed),
                "payroll_approve_fingerprint": order._payroll_fingerprint(),
            }
        )
        order.message_post(
            body=self.env._(
                "Approved by %(user)s; %(count)s account changes listed.",
                user=self.env.user.name,
                count=count,
            )
        )
        return True

    def _payroll_reject(self, reason=None):
        """R31: back to draft with the reason."""
        self.ensure_one()
        self.check_access("read")
        if not (self.env.su or self.env.user.has_group(APPROVER_GROUP)):
            raise UserError(
                self.env._("Only approvers of payroll payments can reject an order.")
            )
        self._payroll_check_to_approve()
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason for the rejection."))
        order = self.sudo()
        order.action_cancel()
        order.cancel2draft()
        order.write(
            {
                "payroll_approval_state": "rejected",
                "payroll_reject_reason": reason.strip(),
                "payroll_reject_uid": self.env.uid,
                "payroll_reject_date": fields.Datetime.now(),
            }
        )
        order.message_post(
            body=self.env._(
                "Rejected by %(user)s: %(reason)s",
                user=self.env.user.name,
                reason=reason.strip(),
            )
        )
        return True

    @api.model
    def _payroll_accounts_changed(self, accounts):
        """R35: an approval whose fingerprint no longer matches is void. The
        changed-account list of orders waiting for approval is refreshed."""
        lines = (
            self.env["account.payment.line"]
            .sudo()
            .search(
                [
                    ("partner_bank_id", "in", accounts.ids),
                    ("payroll_order", "=", True),
                    ("order_id.state", "in", ("open", "generated")),
                ]
            )
        )
        for order in lines.order_id:
            if (
                order.payroll_approval_state == "approved"
                and not order._payroll_is_approved()
            ):
                order.write(
                    dict(
                        self._payroll_approval_reset(),
                        payroll_approval_state="to_approve",
                    )
                )
                order.message_post(
                    body=self.env._(
                        "The approval was voided because the order's lines or bank "
                        "accounts changed. The order must be approved again."
                    )
                )
            if order.payroll_approval_state == "to_approve":
                order._payroll_refresh_changes()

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

    def _payroll_check_approved(self):
        """R29, R35, P-E8."""
        for order in self:
            if not order._payroll_is_approved():
                raise UserError(
                    self.env._(
                        "The order is not approved, or its approval was voided "
                        "because its lines or accounts changed. It must be approved "
                        "before the file is generated."
                    )
                )

    def _payroll_before_generate(self):
        """Checks before the file of a payroll order is made (R19, R29)."""
        self._payroll_check_approved()
        self._payroll_check_commitment()

    def generated2uploaded(self):
        self.ensure_one()
        if not self.payroll_order:
            return super().generated2uploaded()
        self._payroll_require(PAYMENT_GROUPS_OR_PAYROLL)
        # R39: only an approved order; an account changed since the file was
        # made voids the approval (R35).
        self.sudo()._payroll_check_approved()
        # The payments reconcile with the net-pay items while the order is
        # still live; the residual falls by what the lines include (R19).
        res = super(
            AccountPaymentOrder,
            self.sudo().with_context(payroll_reconcile_checked=True),
        ).generated2uploaded()
        self.sudo()._payroll_snapshot()
        return res

    def _payroll_snapshot(self):
        """R36: each line keeps its account as it was when uploaded."""
        self.write({"payroll_upload_date": fields.Datetime.now()})
        for line in self.payment_line_ids:
            account = line.partner_bank_id
            line.with_context(payroll_internal_write=True).write(
                {
                    "payroll_snapshot_number": account.sanitized_acc_number,
                    "payroll_snapshot_bank_id": account.bank_id.id,
                    "payroll_snapshot_holder": account.acc_holder_name,
                }
            )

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
                    **self._payroll_approval_reset(),
                    "payroll_confirm_uid": False,
                    "payroll_confirm_date": False,
                    "payroll_cancel_answer": False,
                    "payroll_cancel_note": False,
                    "payroll_cancel_uid": False,
                    "payroll_cancel_date": False,
                }
            )
            super(AccountPaymentOrder, payroll.sudo()).cancel2draft()
            payroll.sudo().payroll_change_ids.unlink()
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
