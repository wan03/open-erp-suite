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
        # SKELETON: no Christmas computation yet.
        self.salary = None
        return {"legal": ZERO, "extra": ZERO, "taxable": ZERO}

    def _option_name(self, code, option):
        decision = (
            self.env["l10n_do.payroll.decision"]
            .sudo()
            .search([("code", "=", code)], limit=1)
        )
        found = decision.option_ids.filtered(lambda o: o.code == option)
        return found.name or option or ""

    def christmas_values(self):
        # SKELETON
        return {}
