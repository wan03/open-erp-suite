# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The computation of a Christmas payslip (R20-R30 of
specs/l10n_do_payroll_statutory_pay.md): l10n_do_payroll's computation of the
month so far (R8), plus the Christmas lines its rules read as ``do``:

- ``DO_NAV``: the legal amount (R21-R23), or for a complement (R30) the
  recomputed amount less what the year's confirmed payslips paid;
- ``DO_NAV_EXTRA``: the amount above it that the officer typed, or that the
  run's option "pay one twelfth without the cap" gives (R24), less its taxable
  part;
- ``DO_NAV_GRAV``: the part of the year's Christmas amounts above one twelfth
  of the year's ordinary salary that decision D12 ``exento_hasta_doceava``
  makes taxable (R25).

A Christmas payslip charges no additional dependants and pays no education
refund: those are the month's and stay on its regular payslip (our design:
the Christmas salary cannot be encumbered, CT art. 222)."""

from datetime import date

from odoo.addons.l10n_do_payroll.models.computation import DoComputation
from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.ordinary_salary import month_start
from odoo.addons.l10n_do_payroll.models.statutory import format_amount

from .christmas import CHRISTMAS_CODES, EXTRA, LEGAL, TAXABLE

# R28, CT art. 220: the Christmas salary is paid by 20 December.
DEADLINE_MONTH = 12
DEADLINE_DAY = 20


class ChristmasComputation(DoComputation):
    def __init__(self, payslip, contracts):
        super().__init__(payslip, contracts)
        self._christmas = None
        self.salary = None

    # Not on a Christmas payslip -------------------------------------------------

    def dependants(self):
        return 0

    def education_refund(self):
        self._refund = ZERO
        return 0.0

    # Called from the rules -------------------------------------------------------

    def christmas_salary(self):
        """``DO_NAV`` (R21-R23, R30)."""
        return float(self.christmas()["legal"])

    def christmas_extra(self):
        """``DO_NAV_EXTRA``: the exempt part of the amount above the legal one
        (R24, R25)."""
        return float(self.christmas()["extra"] - self.christmas()["taxable"])

    def christmas_taxable(self):
        """``DO_NAV_GRAV``: the taxable part (R25, D12)."""
        return float(self.christmas()["taxable"])

    # The computation --------------------------------------------------------------

    def christmas(self):
        if self._christmas is None:
            self._christmas = self._compute_christmas()
        return self._christmas

    def _year(self):
        slip = self.slip
        if slip.l10n_do_christmas_year:
            return slip.l10n_do_christmas_year
        return (slip.l10n_do_pay_date or slip.date_to).year

    def _compute_christmas(self):
        slip = self.slip.sudo()
        employee = self.employee
        year = self._year()
        collector = self.collector
        pay_date = slip.l10n_do_pay_date
        if pay_date and pay_date > date(year, DEADLINE_MONTH, DEADLINE_DAY):
            collector.warning(
                "N-W1",
                self.env._(
                    "The Christmas salary is paid by 20 December at the latest (CT "
                    "art. 220). Pay date: %(date)s.",
                    date=pay_date.strftime("%d/%m/%Y"),
                ),
            )
        # What the year's other payslips paid counts for a complement only: a
        # second Christmas payslip is refused (N-E1, R29).
        paid = dict.fromkeys(CHRISTMAS_CODES, ZERO)
        if slip.l10n_do_christmas_complement:
            paid = employee._l10n_do_christmas_paid(year, exclude=slip)
            # R30: recomputed without projection, less what was paid.
            origin = slip.l10n_do_christmas_origin_id or slip
            lookup = month_start(origin.l10n_do_pay_date or origin.date_to)
            salary = employee.l10n_do_christmas_salary(
                year, collector=collector, lookup_day=lookup
            )
            legal = max(ZERO, salary.amount - paid[LEGAL])
        else:
            salary = employee.l10n_do_christmas_salary(
                year, pay_date=pay_date, collector=collector
            )
            legal = salary.amount
        self.salary = salary
        if salary.capped:
            option = self._option_name("D11", salary.cap_option)
            collector.info(
                "N-I1",
                self.env._(
                    "Christmas salary limited to five minimum wages: %(cap)s "
                    "(%(option)s).",
                    cap=format_amount(salary.cap),
                    option=option,
                ),
            )
        # R24: typed, or one twelfth without the cap for the whole run.
        extra = dec(self.input(EXTRA))
        if not extra and slip.l10n_do_christmas_uncapped and salary.capped:
            extra = salary.twelfth - salary.amount
        # R25: above one twelfth of the year's ordinary salary, D12.
        limit = salary.twelfth
        before = sum(paid.values(), ZERO)
        total = before + legal + extra
        taxable = ZERO
        if total > limit:
            option = self.decide("D12")
            if option == "exento_hasta_doceava":
                taxable = min(extra, max(ZERO, total - limit - paid[TAXABLE]))
            collector.info(
                "N-I3",
                self.env._(
                    "Exempt Christmas salary: %(exempt)s. Taxable part: "
                    "%(taxable)s.",
                    exempt=format_amount(legal + extra - taxable),
                    taxable=format_amount(taxable),
                ),
            )
        return {
            "legal": money(legal),
            "extra": money(extra),
            "taxable": money(taxable),
        }

    def _option_name(self, code, option):
        decision = (
            self.env["l10n_do.payroll.decision"]
            .sudo()
            .search([("code", "=", code)], limit=1)
        )
        found = decision.option_ids.filtered(lambda o: o.code == option)
        return found.name or option or ""

    def christmas_values(self):
        """What the payslip keeps of its Christmas salary (R26: the run shows
        it per employee; R23, R25: the cap and the exempt and taxable
        parts)."""
        parts = self.christmas()
        salary = self.salary
        return {
            "l10n_do_christmas_ordinary": float(money(salary.ordinary_salary)),
            "l10n_do_christmas_projected": ", ".join(
                f"{month.month:02d}/{month.year}: {format_amount(amount)}"
                for month, amount in salary.projected
            )
            or False,
            "l10n_do_christmas_twelfth": float(salary.twelfth),
            "l10n_do_christmas_cap": float(salary.cap)
            if salary.cap is not None
            else 0.0,
            "l10n_do_christmas_cap_option": self._option_name("D11", salary.cap_option)
            if salary.cap_option
            else False,
            "l10n_do_christmas_amount": float(parts["legal"]),
            "l10n_do_christmas_extra": float(parts["extra"]),
            "l10n_do_christmas_exempt": float(
                parts["legal"] + parts["extra"] - parts["taxable"]
            ),
            "l10n_do_christmas_taxable": float(parts["taxable"]),
        }
