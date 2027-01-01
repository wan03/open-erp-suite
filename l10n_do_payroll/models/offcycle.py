# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Off-cycle payslips (R8, R9 of specs/l10n_do_payroll_statutory_pay.md): a
payslip of the same employee paid between regular ones, with its kind, its pay
date and the month whose withholding it shares; the salary of a regular
period it pays in advance; and the confirmed payslips of a month, which the
computation adds up (computation.DoComputation._month_so_far).

The Christmas, vacation and termination modules give their structures the
Dominican kind ``offcycle`` and the kind of their payslips
(``l10n_do_payslip_kind``); a vacation pay or a settlement sets the days whose
salary it pays in advance."""

import calendar
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError

from .salary_rule import PAYSLIP_KINDS

FIRST_FORTNIGHT_END = 15
HALF = Decimal("0.5")
WHOLE = Decimal("1")


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_payslip_kind = fields.Selection(
        PAYSLIP_KINDS,
        string="Kind of payslip",
        compute="_compute_l10n_do_payslip_kind",
        store=True,
        readonly=False,
        precompute=True,
        help="Regular: the month's or the fortnight's payslip. The other kinds "
        "are off-cycle payslips, paid between regular ones.",
    )
    l10n_do_pay_date = fields.Date(
        string="Pay date",
        help="The day an off-cycle payslip is paid: it shares the withholding of "
        "that month with the month's other payslips.",
    )
    l10n_do_month = fields.Date(
        string="Month of withholding",
        compute="_compute_l10n_do_month",
        store=True,
        index=True,
        help="The month whose contributions and ISR the payslip shares: the month "
        "of the period of a regular payslip, of the pay date of an off-cycle "
        "one, and of the end of a settlement.",
    )
    l10n_do_advance_date_from = fields.Date(
        string="Salary in advance from",
        help="An off-cycle payslip can pay the salary of days of a regular period "
        "before that period's payslip, for example with the vacation pay; that "
        "payslip then deducts it.",
    )
    l10n_do_advance_date_to = fields.Date(string="Salary in advance to")

    @api.depends("struct_id")
    def _compute_l10n_do_payslip_kind(self):
        for payslip in self:
            kind = payslip.struct_id._l10n_do_kind() if payslip.struct_id else False
            if kind == "offcycle":
                payslip.l10n_do_payslip_kind = (
                    payslip.struct_id.l10n_do_payslip_kind or "complement"
                )
            elif kind:
                payslip.l10n_do_payslip_kind = "regular"
            else:
                payslip.l10n_do_payslip_kind = False

    @api.depends("date_from", "date_to", "l10n_do_pay_date", "l10n_do_payslip_kind")
    def _compute_l10n_do_month(self):
        for payslip in self:
            payslip.l10n_do_month = (
                payslip._l10n_do_pay_month() if payslip.date_from else False
            )

    def _l10n_do_offcycle(self):
        self.ensure_one()
        return bool(self.struct_id) and self.struct_id._l10n_do_kind() == "offcycle"

    def _l10n_do_pay_month(self):
        """R8: the first day of the month the payslip belongs to: that of its
        period for a regular payslip, of the end (T) for a settlement, of the
        pay date for another off-cycle payslip."""
        self.ensure_one()
        if not self._l10n_do_offcycle():
            return super()._l10n_do_pay_month()
        if self.l10n_do_payslip_kind == "settlement" or not self.l10n_do_pay_date:
            return self.date_to.replace(day=1)
        return self.l10n_do_pay_date.replace(day=1)

    def _l10n_do_month_payslips(self):
        """R8: the employee's other confirmed Dominican payslips of the same
        month, regular and off-cycle, not refunds and not reversed."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("id", "not in", self.ids),
                    ("employee_id", "=", self.employee_id.id),
                    ("company_id", "=", self.company_id.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_month", "=", self._l10n_do_pay_month()),
                ],
                order="id",
            )
            .filtered(lambda p: p._l10n_do_applies())
        )

    # R9: salary paid in advance ------------------------------------------------------

    def _get_salary_rules(self):
        """R9: a regular Dominican payslip also computes ``DO_SAL_ADEL``, which
        has a line only when an off-cycle payslip paid part of its salary in
        advance. The rule is added here rather than to the structures, so that
        their list of rules stays that of H3 R54 and the company copies made
        before this rule existed compute it too."""
        rules = super()._get_salary_rules()
        if not rules or not self._l10n_do_applies() or self._l10n_do_offcycle():
            return rules
        advance = self.env.ref(
            "l10n_do_payroll.rule_do_sal_adel", raise_if_not_found=False
        )
        if not advance or advance in rules:
            return rules
        return (rules | advance.sudo()).sorted("sequence")

    def _l10n_do_regular_period(self, day):
        """The regular period of ``day`` for the employee's version in force
        then: (start, end, share of the monthly wage): a calendar month, or a
        fortnight for a version paid twice a month (H3 R56)."""
        self.ensure_one()
        version = self.employee_id.l10n_do_version_on(day)
        start, end = day.replace(day=1), month_end(day)
        if version and version.sudo().schedule_pay == "bi-monthly":
            if day.day <= FIRST_FORTNIGHT_END:
                return start, start.replace(day=FIRST_FORTNIGHT_END), HALF
            return start.replace(day=FIRST_FORTNIGHT_END + 1), end, HALF
        return start, end, WHOLE

    def _l10n_do_advance_period(self):
        """The regular period whose salary an off-cycle payslip pays in advance,
        as (start, end, share), or None."""
        self.ensure_one()
        if not (self.l10n_do_advance_date_from and self.l10n_do_advance_date_to):
            return None
        return self._l10n_do_regular_period(self.l10n_do_advance_date_from)

    def _l10n_do_advance_paid(self):
        """Whether a confirmed regular payslip already paid the days this
        off-cycle payslip would pay in advance (R56)."""
        self.ensure_one()
        return bool(
            self.sudo()
            .search(
                [
                    ("id", "not in", self.ids),
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "regular"),
                    ("date_from", "<=", self.l10n_do_advance_date_to),
                    ("date_to", ">=", self.l10n_do_advance_date_from),
                ],
                limit=1,
            )
        )

    def _l10n_do_advance_payslips(self):
        """R9: for a regular payslip, the confirmed off-cycle payslips that paid
        in advance the salary of days of its period."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("id", "not in", self.ids),
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_advance_date_from", ">=", self.date_from),
                    ("l10n_do_advance_date_from", "<=", self.date_to),
                ],
                order="id",
            )
            .filtered(lambda p: p._l10n_do_offcycle())
        )

    def _l10n_do_check_offcycle(self):
        """R8, R9: an off-cycle payslip has a pay date, and the salary it pays in
        advance lies inside one regular period."""
        self.ensure_one()
        if not self.l10n_do_pay_date:
            raise UserError(
                self.env._(
                    "The off-cycle payslip of %(employee)s needs its pay date.",
                    employee=self.employee_id.name,
                )
            )
        start = self.l10n_do_advance_date_from
        end = self.l10n_do_advance_date_to
        if not start and not end:
            return
        if not (start and end) or start > end:
            raise UserError(
                self.env._(
                    "Give the first and the last day of the salary paid in advance."
                )
            )
        period_start, period_end, _share = self._l10n_do_regular_period(start)
        if end > period_end or start < period_start:
            raise UserError(
                self.env._(
                    "The salary paid in advance must lie in a single regular "
                    "period, from %(start)s to %(end)s.",
                    start=period_start.strftime("%d/%m/%Y"),
                    end=period_end.strftime("%d/%m/%Y"),
                )
            )


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_payslip_kind = fields.Selection(
        [kind for kind in PAYSLIP_KINDS if kind[0] != "regular"],
        string="Kind of its payslips",
        help="For an off-cycle structure: the kind of the payslips it computes.",
    )
