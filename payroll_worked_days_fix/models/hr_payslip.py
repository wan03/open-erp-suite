# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Worked days of OCA payroll, corrected by inheritance (OCA/payroll issue #344 with
PR #345, and PR #330). See readme/DESCRIPTION.md for when to remove it."""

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
