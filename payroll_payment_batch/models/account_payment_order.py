# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import PAYMENT_GROUPS_OR_PAYROLL, PAYROLL_GROUPS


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
        return super(AccountPaymentOrder, self.sudo()).open2generated()

    def _payroll_before_generate(self):
        """Checks before the file of a payroll order is made (R19; R29 adds
        the approval)."""
        self._payroll_check_commitment()

    def generated2uploaded(self):
        self.ensure_one()
        if not self.payroll_order:
            return super().generated2uploaded()
        self._payroll_require(PAYMENT_GROUPS_OR_PAYROLL)
        return super(AccountPaymentOrder, self.sudo()).generated2uploaded()

    def action_cancel(self):
        payroll, supplier = self._payroll_split()
        if supplier:
            super(AccountPaymentOrder, supplier).action_cancel()
        if payroll:
            payroll._payroll_require(PAYROLL_GROUPS)
            super(AccountPaymentOrder, payroll.sudo()).action_cancel()
        return True

    def cancel2draft(self):
        payroll, supplier = self._payroll_split()
        if supplier:
            super(AccountPaymentOrder, supplier).cancel2draft()
        if payroll:
            payroll._payroll_require(PAYROLL_GROUPS)
            payroll.sudo().write(
                {"payroll_confirm_uid": False, "payroll_confirm_date": False}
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
