# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R67 of specs/l10n_do_payroll_filings.md: the INFOTEP 0.5 % withheld from
the worker on profit sharing (Ley 116-80 art. 24 b), and on incentives and
bonuses when decision DP4 says so. The rule ``DO_INFOTEP_BONIF`` calls this
object under the name ``do_bonif``."""

from decimal import Decimal

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money

HUNDRED = Decimal(100)
BONUS = "DO_BONIF"
INCENTIVES = "DO_INC"
DP4_BOTH = "participacion_e_incentivos"


class BonusWithholding:
    def __init__(self, computation):
        self.do = computation
        self._amount = None

    def amount(self):
        """The withholding, rounded half up to the cent."""
        if self._amount is None:
            self._amount = self._withholding()
        return float(self._amount)

    def _withholding(self):
        base = self._base()
        if base <= ZERO:
            return ZERO
        rate = self.do.fig("DO_INFOTEP_BONIF")
        if rate is None:
            return ZERO
        return money(base * dec(rate) / HUNDRED)

    def _base(self):
        """The payslip's amounts subject to the 0.5 %: ``DO_BONIF``, and
        ``DO_INC`` when DP4 is ``participacion_e_incentivos``."""
        bonus = dec(self.do.input(BONUS))
        incentives = dec(self.do.input(INCENTIVES))
        base = bonus
        if incentives and self._dp4(needed=bool(bonus)) == DP4_BOTH:
            base += incentives
        return base

    def _dp4(self, needed):
        """DP4 stops a payslip that pays the bonus and incentives until it is
        answered. On a payslip with incentives only, its answer applies once
        the company has one; until then those payslips compute as they did
        before this module (TODO: question Q-PS1 of the PR, as the spec makes
        DP4 needed by every payslip with DO_INC)."""
        do = self.do
        if not needed:
            decision = (
                do.env["l10n_do.payroll.decision"]
                .sudo()
                .search([("code", "=", "DP4")], limit=1)
            )
            if not decision or not decision._answer_in_force(do.day, do.company):
                return None
        return do.decide("DP4")
