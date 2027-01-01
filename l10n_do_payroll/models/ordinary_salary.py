# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The shared definitions of section A of
specs/l10n_do_payroll_statutory_pay.md that read the database: ordinary salary
(R1), salary history (R2), service (R3), average daily wage (R4, D22), daily
and hourly rates (R5, R6) and the Christmas part (R7.1).

Each helper takes an optional ``collector`` (lookup.Collector): what it uses
and what it misses go there, as for a payslip's own computation (H3 R13, R18,
R22). Without one, the helpers that make a computation (average daily wage,
Christmas part, rates) stop with the message of what is missing; the plain
ordinary salary keeps H3's R99 behaviour and counts a month without data as
nothing."""

import calendar
from collections import OrderedDict
from datetime import date, timedelta
from fractions import Fraction

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import paid_time
from .engine import ZERO, dec, money
from .lookup import Collector
from .statutory import (
    AverageDailyWage,
    ChristmasPart,
    anniversary,
    decimal,
    format_month,
    service,
)

STASH = "l10n_do_payroll_computations"
ONE_DAY = timedelta(days=1)
TWELVE = 12


def month_start(day):
    return day.replace(day=1)


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def months_between(date_from, date_to):
    """The first days of the months from ``date_from`` to ``date_to``."""
    month = month_start(date_from)
    while month <= date_to:
        yield month
        month = month_end(month) + ONE_DAY


def days_between(date_from, date_to):
    day = date_from
    while day <= date_to:
        yield day
        day += ONE_DAY


class HrEmployee(models.Model):
    _inherit = "hr.employee"  # pylint: disable=consider-merging-classes-inherited

    # Employment -------------------------------------------------------------------

    def _l10n_do_contract_versions(self):
        """The employee's versions that belong to a contract, oldest first."""
        self.ensure_one()
        return (
            self.sudo()
            .version_ids.filtered(lambda v: v.contract_date_start and v.date_start)
            .sorted("date_version")
        )

    def l10n_do_employed_days(self, date_from, date_to):
        """The days from ``date_from`` to ``date_to`` on which a version of the
        employee's contracts is in force."""
        self.ensure_one()
        employed = set()
        for version in self._l10n_do_contract_versions():
            start = max(date_from, version.date_start)
            end = min(date_to, version.date_end or date_to)
            employed.update(days_between(start, end))
        return employed

    def l10n_do_version_on(self, day):
        """The version in force on ``day``, or the last one before it when the
        contract had ended; None before the first."""
        self.ensure_one()
        versions = self._l10n_do_contract_versions().filtered(
            lambda v: v.date_start <= day
        )
        current = versions.filtered(lambda v: not v.date_end or v.date_end >= day)
        return (current or versions)[-1:] or None

    def l10n_do_employment_end(self, day):
        """The last day of the contract in force on ``day`` or last before it;
        None while it has no end."""
        self.ensure_one()
        version = self.l10n_do_version_on(day)
        if not version:
            return None
        later = self._l10n_do_contract_versions().filtered(
            lambda v: v.date_start >= version.date_start
        )
        ends = later.mapped("date_end")
        return None if not all(ends) else max(ends)

    # R3 -----------------------------------------------------------------------

    def l10n_do_service(self, date_to):
        """R3: the service from the service start (H3 R100) to ``date_to`` (T),
        as a statutory.Service; None before the first version."""
        self.ensure_one()
        version = self.l10n_do_version_on(date_to)
        if not version:
            return None
        return service(version.l10n_do_service_start(), date_to)

    # R5, R6 -------------------------------------------------------------------

    def _l10n_do_figure(self, code, day, collector):
        value = self.env["base.time.parameter"].l10n_do_get_figure(
            code, day, self.company_id, collector=collector
        )
        return None if value is None else dec(value)

    def l10n_do_daily_rate(self, day, collector=None):
        """R5: the monthly wage of the version in force on the reference day
        ``day`` ÷ the daily divisor (23.83, ``DO_DIVISOR_DIARIO``), unrounded.
        The vacation module adds D19 for variable ordinary pay."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        version = self.l10n_do_version_on(day)
        divisor = self._l10n_do_figure("DO_DIVISOR_DIARIO", day, collector)
        if own:
            collector.raise_if_errors()
        if not version or not divisor:
            return ZERO
        return dec(version.sudo().wage) / divisor

    def l10n_do_hourly_rate(self, day, collector=None):
        """R6: the daily rate of the day the hours were worked ÷ the hours of
        the normal working day of the version (H3 R100)."""
        self.ensure_one()
        version = self.l10n_do_version_on(day)
        if not version:
            return ZERO
        hours = dec(version.sudo().l10n_do_working_day_hours())
        rate = self.l10n_do_daily_rate(day, collector=collector)
        return rate / hours if hours else ZERO

    # R4 -----------------------------------------------------------------------

    def l10n_do_average_daily_wage(self, date_to, payslip=None, collector=None):
        """R4: the ordinary salary (R1, R2) of the window ÷ the months worked in
        it ÷ the daily divisor, unrounded, as a statutory.AverageDailyWage.

        The window is the last year ending on ``date_to`` (T), from the service
        start when later. Months worked add up, for each month the window
        touches, the days inside both the window and the service ÷ the days of
        the month; with unpaid leave in the window, decision D22 says whether
        its days count. ``payslip`` is the payslip being computed (R1)."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        employee = self.sudo()
        start = anniversary(date_to, years=-1) + ONE_DAY
        served = employee.l10n_do_service(date_to)
        if served:
            start = max(start, served.start)
        rows = self.env["hr.payslip"].l10n_do_ordinary_salary_months(
            self, start, date_to, payslip=payslip, collector=collector
        )
        ordinary = sum((decimal(row["amount"]) for row in rows), ZERO)
        day = payslip._l10n_do_pay_month() if payslip else month_start(date_to)
        company = (payslip.company_id if payslip else None) or employee.company_id
        unpaid = set()
        leaves = paid_time.leaves(employee, start, date_to).filtered(
            lambda leave: leave.holiday_status_id.l10n_do_work_entry_code
            == paid_time.UNPAID
        )
        for leave in leaves:
            unpaid.update(
                days_between(
                    max(start, leave.request_date_from),
                    min(date_to, leave.request_date_to),
                )
            )
        option = None
        if unpaid:
            option = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                "D22", day, company, collector=collector
            )
        if option != "meses_con_salario":
            unpaid = set()
        employed = employee.l10n_do_employed_days(start, date_to) - unpaid
        months = Fraction(0)
        for month in months_between(start, date_to):
            end = month_end(month)
            worked = sum(1 for d in employed if month <= d <= end)
            months += Fraction(worked, end.day)
        divisor = self.env["base.time.parameter"].l10n_do_get_figure(
            "DO_DIVISOR_DIARIO", day, company, collector=collector
        )
        if own:
            collector.raise_if_errors()
        value = ZERO
        if months and divisor:
            value = ordinary / decimal(months) / dec(divisor)
        return AverageDailyWage(start, date_to, ordinary, months, value)

    # R7.1 ---------------------------------------------------------------------

    def l10n_do_christmas_proportional(
        self, year, date_to=None, payslip=None, collector=None
    ):
        """R7.1, CT art. 220: the ordinary salary of the calendar year up to the
        end of the contract, or of the year, or ``date_to`` when given, ÷ 12
        (rounded to the cent), as a statutory.ChristmasPart. The Christmas
        module adds the cap and the December projection (R22, R23) by
        overriding ``hr.payslip.l10n_do_ordinary_salary_months``."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        start, end = date(year, 1, 1), date(year, 12, 31)
        if date_to:
            end = min(end, date_to)
        else:
            left = self.l10n_do_employment_end(end)
            if left:
                end = min(end, left)
        ordinary = ZERO
        if end >= start:
            rows = self.env["hr.payslip"].l10n_do_ordinary_salary_months(
                self, start, end, payslip=payslip, collector=collector
            )
            ordinary = sum((decimal(row["amount"]) for row in rows), ZERO)
        if own:
            collector.raise_if_errors()
        return ChristmasPart(year, start, end, ordinary, money(ordinary / TWELVE))


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    def _l10n_do_pay_month(self):
        """The first day of the month the payslip belongs to."""
        self.ensure_one()
        return month_start(self.date_from)

    def _l10n_do_ordinary_lines(self):
        """The ordinary salary the payslip pays: its lines of rules flagged as
        ordinary salary (H3 R37), negative on a refund. While the payslip is
        being computed, the lines computed so far."""
        self.ensure_one()
        computation = self.env.cr.cache.get(STASH, {}).get(self.id)
        if computation is not None:
            lines = computation.lines
        else:
            lines = [(line.salary_rule_id, dec(line.total)) for line in self.line_ids]
        total = sum(
            (
                dec(amount)
                for rule, amount in lines
                if rule.l10n_do_ordinary == "yes" and rule._l10n_do_is_pay_item()
            ),
            ZERO,
        )
        if self.credit_note:
            total = -total
        return total

    @api.model
    def _l10n_do_confirmed_payslips(self, employee, date_from, date_to):
        """The employee's confirmed Dominican payslips whose period touches the
        dates, refunds included."""
        return (
            self.sudo()
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "=", "done"),
                    ("date_from", "<=", date_to),
                    ("date_to", ">=", date_from),
                ],
                order="date_from, id",
            )
            .filtered(lambda p: p._l10n_do_applies())
        )

    @api.model
    def l10n_do_ordinary_salary(
        self, employee, date_from, date_to, payslip=None, collector=None
    ):
        """R1 (it replaces H3's R99 helper, same name and first arguments): the
        ordinary salary of ``employee`` from ``date_from`` to ``date_to``,
        rounded to the cent. See ``l10n_do_ordinary_salary_months``."""
        rows = self.l10n_do_ordinary_salary_months(
            employee, date_from, date_to, payslip=payslip, collector=collector
        )
        return float(money(sum((decimal(row["amount"]) for row in rows), ZERO)))

    @api.model
    def _l10n_do_ordinary_salary_rows(self, employee, date_from, date_to, payslip=None):
        """R1, R2: the rows of ``l10n_do_ordinary_salary_months`` by month, with
        what the payslips paid, whether a payslip covers the month (``covered``)
        and its salary-history entry, before choosing between the two."""
        slips = self._l10n_do_confirmed_payslips(employee, date_from, date_to)
        if payslip:
            slips -= payslip
        spans = [(slip, slip.date_from, slip.date_to) for slip in slips]
        if payslip:
            spans.append((payslip, payslip.date_from, payslip.date_to))
        first = month_start(min([date_from] + [start for _s, start, _e in spans]))
        last = month_end(max([date_to] + [end for _s, _b, end in spans]))
        employed = employee.l10n_do_employed_days(first, last)

        rows = OrderedDict()
        for month in months_between(date_from, date_to):
            end = month_end(month)
            in_service = [d for d in days_between(month, end) if d in employed]
            rows[month] = {
                "month": month,
                "amount": ZERO,
                "source": "none",
                "days": sum(1 for d in in_service if date_from <= d <= date_to),
                "service_days": len(in_service),
                "history": None,
                "covered": False,
            }
        for slip, start, end in spans:
            amount = slip._l10n_do_ordinary_lines()
            paid_days = [d for d in days_between(start, end) if d in employed]
            paid_days = paid_days or list(days_between(start, end))
            for month in months_between(start, end):
                if month in rows:
                    rows[month]["covered"] = True
            if not amount:
                continue
            share = amount / len(paid_days)
            for day in paid_days:
                if date_from <= day <= date_to:
                    rows[month_start(day)]["amount"] += share

        histories = (
            self.env["l10n_do.payroll.salary.history"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("month", ">=", month_start(date_from)),
                    ("month", "<=", date_to),
                ]
            )
        )
        for entry in histories:
            if entry.month in rows:
                rows[entry.month]["history"] = entry
        return rows

    @api.model
    def l10n_do_ordinary_salary_months(
        self, employee, date_from, date_to, payslip=None, collector=None
    ):
        """R1, R2: the ordinary salary from ``date_from`` to ``date_to``, one row
        per calendar month the dates touch while the employee is in service.

        Each row is a dict: ``month`` (its first day), ``amount`` (a Decimal,
        unrounded), ``source`` (``payslips``, ``history``, ``missing`` or
        ``none``), ``days`` (the days of the month inside the dates and the
        service), ``service_days`` (the days of the month in service) and
        ``history`` (the salary-history entry, if any).

        Payslips: the lines of rules flagged as ordinary salary on the
        employee's confirmed Dominican payslips, regular and off-cycle,
        refunds counted negative, and on ``payslip`` (the payslip being
        computed). A payslip counts in proportion to the days of its period
        in service that lie inside the dates.

        History (R2): a month uses its history amount only if no confirmed
        Dominican payslip covers any day of it (if both exist, S-W1 warns);
        it counts for the days of the month in service inside the dates. A
        month in service before the month being paid (the month of
        ``payslip``; every month without one) that has neither is missing:
        with a ``collector``, S-E1 names every such month and stops the
        computation; without one, it counts as nothing (H3 R99).

        A module may override this method to change the rows, for example to
        project the months not yet paid (the Christmas salary, R22)."""
        employee = employee.sudo()
        payslip = payslip.sudo() if payslip else None
        rows = self._l10n_do_ordinary_salary_rows(
            employee, date_from, date_to, payslip=payslip
        )
        paid_month = payslip._l10n_do_pay_month() if payslip else None
        missing = []
        result = []
        for month, row in rows.items():
            entry = row["history"]
            if row["covered"]:
                row["source"] = "payslips"
                if entry and collector is not None:
                    collector.warning(
                        "S-W1",
                        self.env._(
                            "%(employee)s has a confirmed payslip and history for "
                            "%(month)s; the payslip was used.",
                            employee=employee.name,
                            month=format_month(month),
                        ),
                    )
            elif not row["days"]:
                continue
            elif entry:
                row["source"] = "history"
                row["amount"] = (
                    dec(entry.amount) * row["days"] / row["service_days"]
                    if row["service_days"]
                    else ZERO
                )
            elif paid_month is None or month < paid_month:
                row["source"] = "missing"
                missing.append(month)
            result.append(row)
        if missing and collector is not None:
            collector.error(
                self.env._(
                    "The ordinary salary of %(employee)s for %(months)s is missing. "
                    "Confirm the payslips of those months or record it in Payroll "
                    "› Configuration › Ordinary salary history.",
                    employee=employee.name,
                    months=", ".join(format_month(month) for month in missing),
                )
            )
        return result


class PayrollSalaryHistory(models.Model):
    """R2: the ordinary salary of a month earned before the suite was used."""

    _name = "l10n_do.payroll.salary.history"
    _description = "Ordinary salary history"
    _order = "employee_id, month desc"

    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, index=True
    )
    month = fields.Date(
        required=True,
        help="The month of the salary; any day of it can be given, the first is kept.",
    )
    amount = fields.Float(
        string="Ordinary salary",
        digits="Payroll",
        required=True,
        help="The ordinary salary earned in the month: salary, commissions and "
        "the other pay that counts as ordinary salary; no overtime, profit "
        "sharing or Christmas salary. Zero is a valid amount.",
    )
    note = fields.Text(
        string="Source",
        required=True,
        help="Where the amount comes from, for example the former payroll "
        "system's register.",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Recorded by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._l10n_do_first_of_month(vals)
        return super().create(vals_list)

    def write(self, vals):
        return super().write(self._l10n_do_first_of_month(vals))

    @staticmethod
    def _l10n_do_first_of_month(vals):
        if vals.get("month"):
            vals["month"] = month_start(fields.Date.to_date(vals["month"]))
        return vals

    @api.constrains("note")
    def _check_note(self):
        for entry in self:
            if not (entry.note or "").strip():
                raise ValidationError(
                    self.env._("Say where the ordinary salary of the month comes from.")
                )

    @api.constrains("employee_id", "month")
    def _check_one_per_month(self):
        for entry in self:
            others = self.sudo().search_count(
                [
                    ("id", "!=", entry.id),
                    ("employee_id", "=", entry.employee_id.id),
                    ("month", "=", entry.month),
                ]
            )
            if others:
                raise ValidationError(
                    self.env._(
                        "%(employee)s already has an ordinary salary for %(month)s.",
                        employee=entry.employee_id.name,
                        month=format_month(entry.month),
                    )
                )

    @api.depends("employee_id", "month")
    def _compute_display_name(self):
        for entry in self:
            month = format_month(entry.month) if entry.month else ""
            entry.display_name = f"{entry.employee_id.name or ''} {month}".strip()
