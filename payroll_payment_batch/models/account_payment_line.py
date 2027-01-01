# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import PAYROLL_GROUPS

# R16: what a payroll user may change on a line of a draft payroll order.
EDITABLE = {"amount_currency", "partner_bank_id"}
# Fields OCA's own flow writes on lines.
INTERNAL = {"date", "payment_ids", "mail_notif_partner_id"}


class AccountPaymentLine(models.Model):
    _inherit = "account.payment.line"

    payroll_payslip_id = fields.Many2one(
        "hr.payslip",
        string="Payslip",
        readonly=True,
        index="btree_not_null",
        ondelete="restrict",
    )
    payroll_order = fields.Boolean(related="order_id.payroll_order", store=True)
    # R36: the account as it was when the order was uploaded.
    payroll_snapshot_number = fields.Char(
        string="Account number when uploaded", readonly=True, copy=False
    )
    payroll_snapshot_bank_id = fields.Many2one(
        "res.bank", string="Bank when uploaded", readonly=True, copy=False
    )
    payroll_snapshot_holder = fields.Char(
        string="Holder when uploaded", readonly=True, copy=False
    )

    def _payroll_not_payroll_user(self):
        return not (self.env.su or self.env.user.has_group(PAYROLL_GROUPS))

    @api.model
    def _payroll_is_net_pay_item(self, item_id):
        item = self.env["account.move.line"].sudo().browse(item_id)
        return bool(item_id and item.payroll_payslip_id)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            order = self.env["account.payment.order"].browse(vals.get("order_id"))
            if (
                order
                and not order.payroll_order
                and self._payroll_is_net_pay_item(vals.get("move_line_id"))
            ):
                raise UserError(self._payroll_supplier_message())
        lines = super().create(vals_list)
        lines._payroll_check_lines()
        lines.move_line_id._payroll_lock()
        lines.move_line_id._payroll_check_commitment()
        return lines

    def write(self, vals):
        user_fields = set(vals) - INTERNAL
        if user_fields and not self.env.context.get("payroll_internal_write"):
            payroll_lines = self.filtered(lambda line: line.order_id.payroll_order)
            if payroll_lines and (
                user_fields - EDITABLE
                or any(line.state != "draft" for line in payroll_lines)
            ):
                raise UserError(self._payroll_edit_message())
        if self._payroll_is_net_pay_item(vals.get("move_line_id")) and any(
            not line.order_id.payroll_order for line in self
        ):
            raise UserError(self._payroll_supplier_message())
        res = super().write(vals)
        if {"move_line_id", "amount_currency", "partner_bank_id", "order_id"} & set(
            vals
        ):
            self._payroll_check_lines()
            self.move_line_id._payroll_lock()
            self.move_line_id._payroll_check_commitment()
        return res

    def _payroll_check_lines(self):
        """R10 (P-E4), R16."""
        for line in self:
            item = line.move_line_id
            if not line.order_id.payroll_order:
                if item.sudo().payroll_payslip_id:
                    raise UserError(line._payroll_supplier_message())
                continue
            if line._payroll_not_payroll_user():
                raise AccessError(
                    self.env._("Only payroll users can change payroll orders.")
                )
            slip = item.sudo().payroll_payslip_id
            if not slip:
                raise UserError(
                    self.env._(
                        "A payroll order pays only net-pay items of payslips; "
                        "lines cannot be typed by hand."
                    )
                )
            if line.payroll_payslip_id != slip:
                line.with_context(payroll_internal_write=True).payroll_payslip_id = slip
            contact = slip.employee_id.work_contact_id
            if line.partner_id != contact:
                raise UserError(
                    self.env._(
                        "The partner of a payroll line is the employee's work "
                        "contact, %(contact)s.",
                        contact=contact.display_name,
                    )
                )
            if line.partner_bank_id not in slip._payroll_salary_accounts():
                raise UserError(
                    self.env._(
                        "The account of a payroll line must be one of the salary "
                        "accounts of %(employee)s.",
                        employee=slip.employee_id.name,
                    )
                )
            if line.company_currency_id.compare_amounts(line.amount_currency, 0) <= 0:
                raise UserError(
                    self.env._("The amount of a payroll line must be above zero.")
                )

    def _payroll_edit_message(self):
        return self.env._(
            "On a draft payroll order you can only change a line's amount, choose "
            "another salary account of the same employee or remove the line."
        )

    @api.ondelete(at_uninstall=False)
    def _unlink_payroll_draft_only(self):
        """R16: lines of a payroll order are removed only while it is draft."""
        for line in self:
            if line.order_id.payroll_order and line.state != "draft":
                raise UserError(self._payroll_edit_message())

    def _payroll_supplier_message(self):
        return self.env._(
            "A supplier payment order cannot include net pay of payslips. Use "
            "“Pay by bank” from the payroll."
        )

    @api.depends("partner_id", "order_id.payment_method_line_id")
    def _compute_mail_notif_partner_id(self):
        """R43: payroll orders never notify."""
        res = super()._compute_mail_notif_partner_id()
        for line in self:
            if line.order_id.payroll_order:
                line.mail_notif_partner_id = False
        return res
