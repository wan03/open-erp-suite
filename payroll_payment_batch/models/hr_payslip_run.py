# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

from .common import PAYROLL_GROUPS

SUMMARY = ("paid", "partial", "in_order", "held", "unpaid")


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"

    payment_currency_id = fields.Many2one(
        related="company_id.currency_id", string="Payment currency"
    )
    payment_paid_count = fields.Integer(
        string="Paid payslips",
        compute="_compute_payment_summary",
        groups=PAYROLL_GROUPS,
    )
    payment_paid_total = fields.Monetary(
        string="Paid payslips amount",
        compute="_compute_payment_summary",
        currency_field="payment_currency_id",
        groups=PAYROLL_GROUPS,
    )
    payment_partial_count = fields.Integer(
        string="Partly paid payslips",
        compute="_compute_payment_summary",
        groups=PAYROLL_GROUPS,
    )
    payment_partial_total = fields.Monetary(
        string="Partly paid payslips amount",
        compute="_compute_payment_summary",
        currency_field="payment_currency_id",
        groups=PAYROLL_GROUPS,
    )
    payment_in_order_count = fields.Integer(
        string="Payslips in orders",
        compute="_compute_payment_summary",
        groups=PAYROLL_GROUPS,
    )
    payment_in_order_total = fields.Monetary(
        string="Payslips in orders amount",
        compute="_compute_payment_summary",
        currency_field="payment_currency_id",
        groups=PAYROLL_GROUPS,
    )
    payment_held_count = fields.Integer(
        string="Held payslips",
        compute="_compute_payment_summary",
        groups=PAYROLL_GROUPS,
    )
    payment_held_total = fields.Monetary(
        string="Held payslips amount",
        compute="_compute_payment_summary",
        currency_field="payment_currency_id",
        groups=PAYROLL_GROUPS,
    )
    payment_unpaid_count = fields.Integer(
        string="Unpaid payslips",
        compute="_compute_payment_summary",
        groups=PAYROLL_GROUPS,
    )
    payment_unpaid_total = fields.Monetary(
        string="Unpaid payslips amount",
        compute="_compute_payment_summary",
        currency_field="payment_currency_id",
        groups=PAYROLL_GROUPS,
    )

    def _compute_payment_summary(self):
        """R18: each confirmed payslip of the run that is not a refund counts once:
        paid, else in a live order, else held, else partly paid, else not paid;
        the totals are the payslips' net pay."""
        for run in self:
            counts = dict.fromkeys(SUMMARY, 0)
            totals = dict.fromkeys(SUMMARY, 0.0)
            slips = run.sudo().slip_ids.filtered(
                lambda slip: slip.state == "done" and not slip.credit_note
            )
            for slip in slips:
                item = slip._net_pay_item()
                if not item:
                    continue
                key = slip._payroll_payment_status(item)
                counts[key] += 1
                totals[key] += abs(item.balance)
            for key in SUMMARY:
                run[f"payment_{key}_count"] = counts[key]
                run[f"payment_{key}_total"] = totals[key]
