# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The employee's vacation: the days earned on each anniversary (R51), the
daily rate of the vacation pay with D19 (R54, R58), the balance, the days paid
in advance and the payout at termination with D20 (R62)."""

import logging
from collections import namedtuple
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.lookup import Collector
from odoo.addons.l10n_do_payroll.models.statutory import (
    anniversary,
    decimal,
    service,
    vacation_proportional_days,
)

from .hr_leave import VacationDays

_logger = logging.getLogger(__name__)

ONE_DAY = timedelta(days=1)
# R51, CT art. 177: 14 working days after each of the first four years of
# service, 18 from the fifth anniversary.
SHORT_DAYS = 14
LONG_DAYS = 18
LONG_FROM = 5
TWELVE = 12
# The ordinary pay lines that pay the wage itself (R58): the rest is variable.
WAGE_CODES = ("DO_SAL", "DO_SAL_ADEL", "DO_SAL_LM", "DO_VAC")
# How far back a late run of the daily job looks (R51).
CATCH_UP_DAYS = 366
LAST_RUN = "l10n_do_payroll_vacation.entitlement_last_day"

Payout = namedtuple("Payout", "remaining proportional credit days rate amount")


def entitlement_days(number):
    """R51: the days earned on the anniversary ``number``."""
    return LONG_DAYS if number >= LONG_FROM else SHORT_DAYS


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # R51: the yearly entitlement ---------------------------------------------------

    def _l10n_do_dominican_version(self, day):
        """The employee's version in force on ``day`` on a Dominican structure,
        or None."""
        self.ensure_one()
        version = self.sudo().l10n_do_version_on(day)
        if not version or (version.date_end and version.date_end < day):
            return None
        if not version.struct_id or not version.struct_id._l10n_do_kind():
            return None
        return version

    @api.model
    def l10n_do_create_vacation_allocations(self, day, employees=None):
        """R51: for each employee whose ``day`` is an anniversary of the service
        start (R3), an approved "Vacaciones" allocation of the service year
        just completed: 14 days at anniversaries 1 to 4, 18 from the 5th. It
        has no end (CT art. 182). Running it again for the same day creates
        nothing more. Returns the allocations created."""
        Allocation = self.env["hr.leave.allocation"].sudo()
        leave_type = self.env["hr.leave.type"]._l10n_do_vacation_type()
        eve = day - ONE_DAY
        if employees is None:
            # The country of a company is not stored: read it from each
            Company = self.env["res.company"].sudo()
            companies = Company.search([])  # pylint: disable=no-search-all
            companies = companies.filtered(lambda c: c.country_id.code == "DO")
            employees = self.sudo().search(
                [("company_id", "in", companies.ids)], order="id"
            )
        created = Allocation
        for employee in employees.sudo():
            version = employee._l10n_do_dominican_version(eve)
            if not version:
                continue
            start = version.l10n_do_service_start()
            served = service(start, eve)
            if served.years < 1 or served.months or served.days:
                continue
            year_start = anniversary(start, served.years - 1)
            if Allocation.search_count(
                [
                    ("employee_id", "=", employee.id),
                    ("holiday_status_id", "=", leave_type.id),
                    ("l10n_do_vacation_rule", "in", ("14", "18")),
                    ("l10n_do_service_year_start", "=", year_start),
                    ("state", "!=", "refuse"),
                ]
            ):
                continue
            days = entitlement_days(served.years)
            allocation = Allocation.with_context(mail_create_nolog=True).create(
                {
                    "holiday_status_id": leave_type.id,
                    "employee_id": employee.id,
                    "allocation_type": "regular",
                    "number_of_days": days,
                    "date_from": day,
                    "l10n_do_vacation_rule": str(days),
                    "l10n_do_service_year": served.years,
                    "l10n_do_service_year_start": year_start,
                    "l10n_do_service_year_end": eve,
                }
            )
            if allocation.state != "validate":
                allocation._action_validate()
            created |= allocation
        return created

    @api.model
    def _cron_l10n_do_vacation_entitlement(self):
        """R51: the daily job. It runs every day not run yet since the last run
        (at most a year back), so that a late run creates the same allocations
        as runs on time."""
        today = fields.Date.context_today(self)
        Param = self.env["ir.config_parameter"].sudo()
        last = fields.Date.to_date(Param.get_param(LAST_RUN) or False)
        day = max(last + ONE_DAY, today - timedelta(CATCH_UP_DAYS)) if last else today
        while day <= today:
            created = self.l10n_do_create_vacation_allocations(day)
            if created:
                _logger.info("Vacation earned on %s: %d allocations", day, len(created))
            day += ONE_DAY
        Param.set_param(LAST_RUN, fields.Date.to_string(today))

    # Balance and days paid in advance ---------------------------------------------

    def l10n_do_vacation_balance(self, day=None, exclude=None):
        """The vacation days acquired by ``day`` (all by default) and not taken
        by an approved or requested vacation, other than ``exclude``."""
        self.ensure_one()
        domain = [
            ("employee_id", "=", self.id),
            ("holiday_status_id.l10n_do_vacation", "=", True),
            ("state", "=", "validate"),
        ]
        if day:
            domain.append(("date_from", "<=", day))
        allocations = self.env["hr.leave.allocation"].sudo().search(domain)
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "in", ("confirm", "validate1", "validate")),
                ]
            )
        )
        if exclude:
            leaves -= exclude
        acquired = sum((dec(a.number_of_days) for a in allocations), ZERO)
        taken = sum((dec(leave.number_of_days) for leave in leaves), ZERO)
        return acquired - taken

    def _l10n_do_vacation_unpaid_after(self, day):
        """R62: the days after ``day`` (T) of the vacations approved or
        requested and not paid by a payslip. The balance counts them as
        taken, but the employee will not take them once employment ends, so
        the payout pays them. Days a payslip pays (confirmed or not) stay
        out: the payout does not pay them a second time."""
        self.ensure_one()
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "in", ("confirm", "validate1", "validate")),
                    ("request_date_to", ">", day),
                ]
            )
        )
        return sum(
            (
                leave.l10n_do_vacation_days(day + relativedelta(days=1))
                for leave in leaves
                if not leave._l10n_do_payment_counts()
            ),
            ZERO,
        )

    def _l10n_do_vacation_credit(self, exclude=None):
        """Vacation days paid and not taken (issue #344): over the vacations
        whose pay is confirmed, the days paid less the days the vacation still
        takes (none once refused or cancelled), less the days that vacations
        still being paid take from these. Never below zero."""
        # Issue #344, question 1 (as built): the days are used by the next vacation
        # pay and the payout, not deducted from the salary.
        self.ensure_one()
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("l10n_do_vacation_payslip_id", "!=", False),
                ]
            )
        )
        if exclude:
            leaves -= exclude
        credit = ZERO
        for leave in leaves.filtered(lambda leave: leave._l10n_do_payment_counts()):
            if leave.l10n_do_vacation_payslip_id.state == "done":
                taken = dec(leave.number_of_days) if leave._l10n_do_taken() else ZERO
                credit += dec(leave.l10n_do_vacation_days_paid) - taken
            else:
                credit -= dec(leave.l10n_do_vacation_days_credit)
        return max(credit, ZERO)

    # R54, R58: the daily rate ------------------------------------------------------

    def _l10n_do_has_variable_pay(self, date_from, date_to):
        """R58: whether the employee had ordinary pay other than the wage from
        ``date_from`` to ``date_to``: an ordinary line other than the salary on
        a confirmed payslip, or a month of salary history above the wage."""
        # Issue #344, question 5 (as built): this test of variable pay is ours.
        self.ensure_one()
        Payslip = self.env["hr.payslip"]
        slips = Payslip._l10n_do_confirmed_payslips(self, date_from, date_to)
        for line in slips.line_ids:
            rule = line.salary_rule_id
            if (
                rule.l10n_do_ordinary == "yes"
                and rule._l10n_do_is_pay_item()
                and line.code not in WAGE_CODES
                and line.total
            ):
                return True
        histories = (
            self.env["l10n_do.payroll.salary.history"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("month", ">=", date_from.replace(day=1)),
                    ("month", "<=", date_to),
                ]
            )
        )
        covered = {
            month
            for slip in slips
            for month in (slip.date_from.replace(day=1), slip.date_to.replace(day=1))
        }
        for entry in histories:
            if entry.month in covered:
                continue
            end = entry.month + relativedelta(months=1) - ONE_DAY
            wages = [
                dec(v.wage)
                for v in self.sudo()._l10n_do_contract_versions()
                if v.date_start <= end and (not v.date_end or v.date_end >= entry.month)
            ]
            if wages and money(entry.amount) > money(max(wages)):
                return True
        return False

    def l10n_do_vacation_daily_rate(self, day, collector=None, payslip=None):
        """R54, R58: the daily rate of a vacation whose reference day is ``day``
        (the day before it starts): the version's wage ÷ 23.83 (R5); with
        ordinary pay other than the wage in the 12 months before, as decision
        D19 says. Unrounded."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        employee = self.sudo()
        first = day.replace(day=1) - relativedelta(months=TWELVE)
        option = None
        if employee._l10n_do_has_variable_pay(first, day):
            company = employee.company_id
            option = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                "D19", day, company, collector=collector
            )
        if option in ("ultimo_mes", "promedio_12_meses"):
            months = 1 if option == "ultimo_mes" else TWELVE
            last = day.replace(day=1) - ONE_DAY
            if day == day + relativedelta(day=31):
                last = day  # the reference day ends a month: that month is full
            start = (last + ONE_DAY) - relativedelta(months=months)
            rows = self.env["hr.payslip"].l10n_do_ordinary_salary_months(
                employee, start, last, payslip=payslip, collector=collector
            )
            ordinary = sum((decimal(row["amount"]) for row in rows), ZERO)
            divisor = employee._l10n_do_figure("DO_DIVISOR_DIARIO", day, collector)
            if own:
                collector.raise_if_errors()
            if not divisor:
                return ZERO
            return ordinary / months / divisor
        rate = employee.l10n_do_daily_rate(day, collector=collector)
        if own:
            collector.raise_if_errors()
        return rate

    # R53: the end of a vacation -----------------------------------------------------

    def l10n_do_vacation_end_date(self, start, days, d18=None):
        """R53: the last day of a vacation of ``days`` vacation days from
        ``start`` on the employee's schedule, a short Saturday counting as
        ``d18`` says (the company's answer when not given)."""
        self.ensure_one()
        version = self.sudo().l10n_do_version_on(start)
        calendar = (
            version.resource_calendar_id if version else None
        ) or self.sudo().resource_calendar_id
        counter = VacationDays(calendar)
        if d18 is None:
            d18 = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                "D18", start, self.sudo().company_id
            )
        return counter.end_date(start, days, d18)

    # R62: the payout at termination ------------------------------------------------

    def l10n_do_vacation_payout(self, date_to, collector=None, payslip=None):
        """R62 (CT arts. 182, 184): the days of all "Vacaciones" allocations not
        taken, plus the proportional days of R7.2 for the service year in
        progress on ``date_to`` (T) as decision D20 allows, less the days paid
        in advance and not taken, × the daily rate (R5, D19) on T. The
        termination module puts the amount on the settlement as
        ``DO_VAC_NOD``."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        employee = self.sudo()
        remaining = max(
            employee.l10n_do_vacation_balance(date_to)
            + employee._l10n_do_vacation_unpaid_after(date_to),
            ZERO,
        )
        proportional = ZERO
        version = employee.l10n_do_version_on(date_to)
        if version:
            served = service(version.l10n_do_service_start(), date_to)
            days = vacation_proportional_days(served)
            if days:
                option = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                    "D20", date_to, employee.company_id, collector=collector
                )
                if option == "escala_180_siempre" or (
                    option == "escala_180_primer_anio" and served.years < 1
                ):
                    proportional = dec(days)
        credit = min(employee._l10n_do_vacation_credit(), remaining + proportional)
        total = remaining + proportional - credit
        rate = ZERO
        if total:
            rate = employee.l10n_do_vacation_daily_rate(
                date_to, collector=collector, payslip=payslip
            )
        if own:
            collector.raise_if_errors()
        return Payout(remaining, proportional, credit, total, rate, money(total * rate))
