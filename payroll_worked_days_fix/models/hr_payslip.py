# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Worked days of OCA payroll, corrected by inheritance (OCA/payroll issue #344 with
PR #345, and PR #330), and the company of its refunds (issue #340). See
readme/DESCRIPTION.md for when to remove it."""

from datetime import datetime, time

from pytz import timezone

from odoo import models

# Context key that switches the corrections off, so that tests can run released
# payroll's own code and see whether it still needs them (tests/test_still_needed.py).
OFF = "payroll_worked_days_fix_off"


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    def _worked_days_window(self, contract, day_from, day_to):
        """The part of [day_from, day_to] in which the employment version is in
        effect, as datetimes in the time zone of the version's working schedule,
        or None when the version is not in effect on any day of it."""
        start = day_from.date()
        end = day_to.date()
        if contract.date_start:
            start = max(start, contract.date_start)
        if contract.date_end:
            end = min(end, contract.date_end)
        if start > end:
            return None
        calendar = contract.resource_calendar_id
        tz = timezone(calendar.tz or contract.employee_id.tz or "UTC")
        return (
            tz.localize(datetime.combine(start, time.min)),
            tz.localize(datetime.combine(end, time.max)),
        )

    def _compute_leave_days(self, contract, day_from, day_to):
        if self.env.context.get(OFF):
            return super()._compute_leave_days(contract, day_from, day_to)
        window = self._worked_days_window(contract, day_from, day_to)
        if not window:
            return []
        leaves = list(super()._compute_leave_days(contract, *window))
        for leave in leaves:
            # A company-wide holiday has no leave type, and with
            # hr_work_entry_holidays the lookup of its work entry type gives an
            # empty record instead of payroll's "GLOBAL" default (issue #344).
            if not leave.get("code"):
                leave["code"] = "GLOBAL"
                leave["sequence"] = 5
        return leaves

    def _compute_worked_days(self, contract, day_from, day_to):
        if self.env.context.get(OFF):
            return super()._compute_worked_days(contract, day_from, day_to)
        window = self._worked_days_window(contract, day_from, day_to)
        if not window:
            return {
                "name": self.env._("Normal Working Days paid at 100%"),
                "sequence": 1,
                "code": "WORK100",
                "number_of_days": 0.0,
                "number_of_hours": 0.0,
                "contract_id": contract.id,
            }
        return super()._compute_worked_days(contract, *window)

    # The company of a refund (issue #340) -------------------------------------

    def copy(self, default=None):
        """Payroll refunds a payslip by copying it, and does not copy its
        company: a refund always belongs to the company of the payslip it
        refunds."""
        default = dict(default or {})
        if (
            default.get("credit_note")
            and "company_id" not in default
            and len(self.company_id) == 1
            and not self.env.context.get(OFF)
        ):
            default["company_id"] = self.company_id.id
        return super().copy(default)

    def refund_sheet(self):
        """Refund the payslips of each company in that company, whichever
        company the user is working in: the refund's number comes from its
        company's sequence, and its entry reads its company's accounts."""
        if self.env.context.get(OFF) or self.company_id <= self.env.company:
            return super().refund_sheet()
        res = {}
        refunds = self.browse()
        for company in self.company_id:
            payslips = self.filtered(lambda p, company=company: p.company_id == company)
            res = super(HrPayslip, payslips.with_company(company)).refund_sheet()
            refunds |= payslips.refunded_id
        without_company = self.filtered(lambda p: not p.company_id)
        if without_company:
            res = super(HrPayslip, without_company).refund_sheet()
            refunds |= without_company.refunded_id
        res["domain"] = [("id", "in", refunds.ids)]
        return res
