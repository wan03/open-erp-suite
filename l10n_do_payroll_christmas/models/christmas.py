# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The Christmas salary of section B of specs/l10n_do_payroll_statutory_pay.md:
the amount (R21) from the year's ordinary salary with December projected (R22),
the cap of five minimum wages (R23, decision D11), and what the employee was
already paid for a year (R29).

``hr.employee.l10n_do_christmas_salary`` is the one place that computes the
amount: the Christmas payslip, the run, the differences after December (R30),
the written statement for leavers (R27) and the termination module's
settlement use it."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from odoo import models

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.lookup import Collector
from odoo.addons.l10n_do_payroll.models.ordinary_salary import (
    month_end,
    month_start,
    months_between,
)
from odoo.addons.l10n_do_payroll.models.statutory import (
    decimal,
    format_amount,
    format_month,
)

ONE_DAY = timedelta(days=1)
FIVE = Decimal("5")
TWELVE = Decimal("12")
# The lines that pay the Christmas salary (Appendix B).
LEGAL = "DO_NAV"
EXTRA = "DO_NAV_EXTRA"
TAXABLE = "DO_NAV_GRAV"
CHRISTMAS_CODES = (LEGAL, EXTRA, TAXABLE)
# R23, D11: the figure of each option's minimum wage; ``minimo_empresa`` is
# the company's own (l10n_do_payroll R30).
CAP_FIGURES = {"smn": "DO_SMN", "minimo_micro": "DO_MIN_WAGE_MICRO"}
CAP_OPTIONS = ("minimo_empresa", "smn", "minimo_micro")


@dataclass(frozen=True)
class ChristmasSalary:
    """R21-R23: the Christmas salary of a year.

    ``ordinary_salary`` is the year's ordinary salary up to ``date_to`` with
    the projected months (``projected``: (month, amount) pairs) included;
    ``twelfth`` is its twelfth, rounded to the cent; ``cap`` is five minimum
    wages of the option ``cap_option`` of D11 (None when D11 has no answer and
    is not needed); ``amount`` (``DO_NAV``) is the smaller of the twelfth and
    the cap."""

    year: int
    date_from: date
    date_to: date
    ordinary_salary: Decimal
    projected: tuple
    twelfth: Decimal
    cap: Decimal | None
    cap_option: str | None
    amount: Decimal

    @property
    def capped(self):
        """Whether the cap limits the amount."""
        return self.cap is not None and self.twelfth > self.cap


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def l10n_do_christmas_salary(
        self,
        year,
        date_to=None,
        pay_date=None,
        payslip=None,
        collector=None,
        lookup_day=None,
    ):
        """R21-R23: the Christmas salary of ``year``, as a ChristmasSalary.

        The ordinary salary (R1, R2) runs from 1 January to the end of the
        contract, or of the year, or ``date_to`` when given (R7.1). With a
        ``pay_date`` (a Christmas payslip, R22), each month from the pay
        date's month on that has no confirmed regular payslip is projected at
        the wage of the versions in force in it, in proportion to its days of
        employment, and reported as N-I2; the months before follow R2 and stop
        with S-E1 when missing. Without a pay date nothing is projected (the
        written statement of R27, the recomputation of R30, a settlement).
        ``payslip`` is the payslip being computed whose own ordinary lines
        count (a settlement, R1).

        The cap (R23) is looked up on ``lookup_day``, by default the first day
        of the pay date's month or of the last month counted. Decision D11 is
        needed only when the twelfth is above the smallest cap its options can
        give.

        With a ``collector``, what is missing goes there; without one, the
        computation stops with it."""
        self.ensure_one()
        own = collector is None
        collector = Collector() if own else collector
        employee = self.sudo()
        start, end = date(year, 1, 1), date(year, 12, 31)
        if date_to:
            end = min(end, date_to)
        else:
            left = employee.l10n_do_employment_end(end)
            if left:
                end = min(end, left)
        ordinary = ZERO
        projected = []
        if end >= start:
            ordinary, projected = employee._l10n_do_christmas_ordinary(
                start, end, pay_date, payslip, collector
            )
        twelfth = money(ordinary / TWELVE)
        day = lookup_day or month_start(pay_date or max(start, end))
        cap, option = employee._l10n_do_christmas_cap(twelfth, day, collector)
        amount = min(twelfth, cap) if cap is not None else twelfth
        if own:
            collector.raise_if_errors()
        return ChristmasSalary(
            year,
            start,
            end,
            ordinary,
            tuple(projected),
            twelfth,
            cap,
            option,
            amount,
        )

    def _l10n_do_christmas_ordinary(self, start, end, pay_date, payslip, collector):
        """R21, R22: the ordinary salary from ``start`` to ``end`` with the
        months from the pay date's month on projected; returns the total and
        the projected (month, amount) pairs."""
        self.ensure_one()
        Payslip = self.env["hr.payslip"].sudo()
        first_projected = month_start(pay_date) if pay_date else None
        actual_end = end
        if first_projected and first_projected <= end:
            actual_end = first_projected - ONE_DAY
        total = ZERO
        projected = []
        if actual_end >= start:
            rows = Payslip.l10n_do_ordinary_salary_months(
                self, start, actual_end, payslip=payslip, collector=collector
            )
            total += sum((decimal(row["amount"]) for row in rows), ZERO)
        if not first_projected:
            return total, projected
        for month in months_between(max(start, first_projected), end):
            first, last = max(start, month), min(end, month_end(month))
            if Payslip._l10n_do_regular_paid(self, month):
                rows = Payslip.l10n_do_ordinary_salary_months(
                    self, first, last, collector=collector
                )
                total += sum((decimal(row["amount"]) for row in rows), ZERO)
                continue
            amount = self._l10n_do_projected_wage(month, first, last)
            if not amount:
                continue
            total += amount
            projected.append((month, amount))
            collector.info(
                "N-I2",
                self.env._(
                    "Month projected at the wage in force: %(month)s, %(amount)s.",
                    month=format_month(month),
                    amount=format_amount(amount),
                ),
            )
        return total, projected

    def _l10n_do_projected_wage(self, month, first, last):
        """R22: the monthly wage of the version in force on each day from
        ``first`` to ``last`` that the employee is employed, in proportion to
        the calendar days of ``month``; unrounded."""
        self.ensure_one()
        days = month_end(month).day
        total = ZERO
        for day in sorted(self.l10n_do_employed_days(first, last)):
            version = self.l10n_do_version_on(day)
            if version:
                total += dec(version.sudo().wage) / days
        return total

    def _l10n_do_christmas_caps(self, day, collector):
        """R23: five times each minimum wage D11 can name, on ``day``; an
        option whose figure is missing gives None (recorded)."""
        self.ensure_one()
        company = self.company_id
        Parameter = self.env["base.time.parameter"]
        wages = {"minimo_empresa": company.l10n_do_min_wage(day, collector)}
        for option, code in CAP_FIGURES.items():
            wages[option] = Parameter.l10n_do_get_figure(
                code, day, company, collector=collector
            )
        return {
            option: None if wage is None else money(FIVE * dec(wage))
            for option, wage in wages.items()
        }

    def _l10n_do_christmas_cap(self, twelfth, day, collector):
        """R23, D11: the cap and the option that gives it, as (cap, option).

        D11 is needed only when ``twelfth`` is above the smallest of the three
        caps: below it every option gives the same amount. Then the cap shown
        is that of D11's answer when there is one, else none."""
        self.ensure_one()
        company = self.company_id
        Decision = self.env["l10n_do.payroll.decision"]
        scratch = Collector()
        caps = self._l10n_do_christmas_caps(day, scratch)
        for message in scratch.errors:
            collector.error(message)
        if any(cap is None for cap in caps.values()):
            return None, None
        if twelfth > min(caps.values()):
            option = Decision.l10n_do_get_decision(
                "D11", day, company, collector=collector
            )
            if option not in caps:
                return None, None
            # What the payslip used, for its snapshot (H3 R18).
            self._l10n_do_christmas_caps(day, collector)
            return caps[option], option
        option = Decision.l10n_do_get_decision("D11", day, company, collector=scratch)
        if option in caps:
            return caps[option], option
        return None, None

    # R29: what was already paid ---------------------------------------------------

    def _l10n_do_christmas_payslips(self, year, exclude=None):
        """The confirmed payslips, not refunds and not reversed, that paid the
        employee's Christmas salary of ``year``: the Christmas payslips of the
        year, complements included, and the payslips ending in the year that
        have a Christmas line (a settlement, R27 with D13
        ``con_liquidacion``)."""
        self.ensure_one()
        exclude = exclude or self.env["hr.payslip"]
        payslips = (
            self.env["hr.payslip"]
            .sudo()
            .search(
                [
                    ("id", "not in", exclude.ids),
                    ("employee_id", "=", self.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("line_ids.code", "in", CHRISTMAS_CODES),
                    "|",
                    ("l10n_do_christmas_year", "=", year),
                    "&",
                    ("l10n_do_christmas_year", "=", False),
                    "&",
                    ("date_to", ">=", date(year, 1, 1)),
                    ("date_to", "<=", date(year, 12, 31)),
                ],
                order="id",
            )
        )
        return payslips.filtered(lambda p: p._l10n_do_christmas_year_paid() == year)

    def _l10n_do_christmas_paid(self, year, exclude=None):
        """What the employee was paid for the Christmas salary of ``year``, by
        line code, rounded to the cent."""
        self.ensure_one()
        paid = dict.fromkeys(CHRISTMAS_CODES, ZERO)
        for payslip in self._l10n_do_christmas_payslips(year, exclude):
            for line in payslip.line_ids:
                if line.code in paid:
                    paid[line.code] += money(line.total)
        return paid
