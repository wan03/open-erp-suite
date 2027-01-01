# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Vacation pay on payslips (R54-R59): the payslip that pays a vacation fills
H3's pay item ``DO_VAC`` with the days × the daily rate; an off-cycle "Pago de
vacaciones" also pays the salary earned before it (R56, with H3's salary paid
in advance, R9). A regular payslip takes the vacation days out of its paid
time (R57, in l10n_do_payroll's paid time) and warns when a vacation of its
period is not paid (V-W1).

A draft payslip computed before a vacation of its period was approved, changed
or paid, or before the month's other payslips were confirmed, is computed
again when it is confirmed, so that it never pays days already paid
(issue #344)."""

import hashlib
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.statutory import format_days, format_rate

VACATION_INPUT = "DO_VAC"
ONE_DAY_DELTA = timedelta(days=1)


class HrPayslipInput(models.Model):
    _inherit = "hr.payslip.input"

    l10n_do_vacation = fields.Boolean(
        string="Computed vacation pay",
        readonly=True,
        help="Filled from the vacations the payslip pays; computing the payslip "
        "again replaces it.",
    )


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_vacation_leave_ids = fields.One2many(
        "hr.leave",
        "l10n_do_vacation_payslip_id",
        string="Vacations paid",
        readonly=True,
    )
    l10n_do_vacation_stamp = fields.Char(
        string="Vacation fingerprint", readonly=True, copy=False
    )

    # Computation --------------------------------------------------------------------

    def _get_baselocaldict(self, contracts):
        localdict = super()._get_baselocaldict(contracts)
        computation = localdict.get("do")
        if computation is not None:
            self._l10n_do_vacation_pay(computation.collector)
            self._l10n_do_unpaid_vacation_warnings(computation.collector)
        return localdict

    def _l10n_do_vacation_pay(self, collector):
        """R54, R55, R58: ``DO_VAC`` = the days of each approved vacation the
        payslip pays × its daily rate on the day before it starts; days that an
        earlier vacation pay paid and that were not taken are not paid again.
        A pay date after the day before the vacation adds V-W1."""
        self.ensure_one()
        slip = self.sudo()
        leaves = slip.l10n_do_vacation_leave_ids.sorted(
            lambda leave: (leave.request_date_from, leave.id)
        )
        dropped = leaves.filtered(lambda leave: leave.state != "validate")
        if dropped:
            dropped.with_context(l10n_do_vacation_sync=True).write(
                {"l10n_do_vacation_payslip_id": False}
            )
        leaves -= dropped
        slip.input_line_ids.filtered("l10n_do_vacation").unlink()
        if not leaves:
            return
        employee = slip.employee_id
        credit = employee._l10n_do_vacation_credit(exclude=leaves)
        pay_date = slip._l10n_do_vacation_pay_date()
        total = ZERO
        names = []
        for leave in leaves:
            days = dec(leave.number_of_days)
            used = min(credit, days)
            credit -= used
            paid = days - used
            reference = leave.request_date_from - ONE_DAY_DELTA
            rate = employee.l10n_do_vacation_daily_rate(
                reference, collector=collector, payslip=slip
            )
            amount = money(paid * rate)
            total += amount
            leave.with_context(l10n_do_vacation_sync=True).write(
                {
                    "l10n_do_vacation_days_paid": float(paid),
                    "l10n_do_vacation_days_credit": float(used),
                    "l10n_do_vacation_daily_rate": float(rate),
                    "l10n_do_vacation_amount": float(amount),
                    "l10n_do_vacation_pay_date": pay_date,
                }
            )
            names.append(
                self.env._(
                    "%(days)s days × %(rate)s",
                    days=format_days(paid),
                    rate=format_rate(rate),
                )
            )
            if used:
                collector.info(
                    "V-I1",
                    self.env._(
                        "%(days)s days of the vacation from %(date)s were paid "
                        "before, with a vacation that was shortened or cancelled.",
                        days=format_days(used),
                        date=leave.request_date_from.strftime("%d/%m/%Y"),
                    ),
                )
            late = leave._l10n_do_late_message(pay_date)
            if late:
                collector.warning("V-W1", late)
        self.env["hr.payslip.input"].sudo().create(
            {
                "payslip_id": slip.id,
                "code": VACATION_INPUT,
                "name": self.env._("Vacation: %(detail)s", detail="; ".join(names)),
                "contract_id": slip.contract_id.id,
                "amount": float(total),
                "l10n_do_vacation": True,
            }
        )

    def _l10n_do_vacation_pay_date(self):
        """The day the payslip pays: the pay date of an off-cycle payslip, the
        end of the period of a regular one."""
        self.ensure_one()
        if self._l10n_do_offcycle():
            return self.l10n_do_pay_date or self.date_to
        return self.date_to

    def _l10n_do_period_vacations(self):
        """The employee's approved vacations that touch the payslip's
        period."""
        self.ensure_one()
        return (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "=", "validate"),
                    ("request_date_from", "<=", self.date_to),
                    ("request_date_to", ">=", self.date_from),
                ],
                order="request_date_from, id",
            )
        )

    def _l10n_do_unpaid_vacation_warnings(self, collector):
        """R55, R57: a regular payslip takes the days of the vacations of its
        period out of the pay; one of them that no payslip pays adds V-W1."""
        # Issue #344, question 4 (as built): V-W1 on the regular payslip too.
        self.ensure_one()
        if self._l10n_do_offcycle():
            return
        for leave in self._l10n_do_period_vacations():
            if leave._l10n_do_payment_counts():
                continue
            collector.warning("V-W1", leave._l10n_do_late_message(None))

    # A draft computed before the vacation changed ------------------------------------

    def _l10n_do_vacation_fingerprint(self):
        """What the payslip's pay depends on besides its own inputs: the
        vacations of its period and those it pays, the salary other payslips
        paid in advance for it and the month's confirmed payslips."""
        self.ensure_one()
        slip = self.sudo()
        leaves = slip._l10n_do_period_vacations() | slip.l10n_do_vacation_leave_ids
        parts = [
            (
                leave.id,
                str(leave.request_date_from),
                str(leave.request_date_to),
                leave.state,
                round(leave.number_of_days, 2),
                leave.l10n_do_vacation_payslip_id.id,
            )
            for leave in leaves.sorted("id")
        ]
        others = slip._l10n_do_month_payslips()
        if not slip._l10n_do_offcycle():
            others |= slip._l10n_do_advance_payslips()
        parts.append(tuple(sorted(others.ids)))
        return hashlib.sha256(repr(parts).encode()).hexdigest()

    def compute_sheet(self):
        res = super().compute_sheet()
        for slip in self.filtered(lambda p: p._l10n_do_applies() and p.state != "done"):
            slip.sudo().l10n_do_vacation_stamp = slip._l10n_do_vacation_fingerprint()
        return res

    def action_payslip_done(self):
        """Issue #344: a draft computed before a vacation of its period (or the
        month's other payslips) changed is computed again before it is
        confirmed, even where payslips are not computed on confirmation."""
        stale = self.filtered(
            lambda p: p._l10n_do_applies()
            and p.state in ("draft", "verify")
            and not p.credit_note
            and p.line_ids
            and p.l10n_do_vacation_stamp != p._l10n_do_vacation_fingerprint()
        )
        if stale:
            stale.compute_sheet()
        return super().action_payslip_done()

    @api.model
    def _l10n_do_vacation_payslip_values(self, leave, pay_date):
        """R55, R56: the values of the off-cycle "Pago de vacaciones" of
        ``leave`` paid on ``pay_date``: it also pays in advance the salary of
        the regular period in which the vacation starts, from the period's
        start to the day before the vacation, when it is paid in that period or
        later."""
        employee = leave.employee_id.sudo()
        company = employee.company_id
        start = leave.request_date_from
        eve = start - ONE_DAY_DELTA
        period_start, _end, _share = self.new(
            {"employee_id": employee.id}
        )._l10n_do_regular_period(start)
        values = {
            "employee_id": employee.id,
            "company_id": company.id,
            "struct_id": company.l10n_do_payroll_structure("offcycle").id,
            "l10n_do_payslip_kind": "vacation",
            "l10n_do_pay_date": pay_date,
            "date_from": pay_date,
            "date_to": pay_date,
        }
        # Issue #344, question 3 (as built): paid before the period starts, the
        # payslip advances no salary.
        if period_start <= eve and pay_date >= period_start:
            values.update(
                date_from=period_start,
                date_to=eve,
                l10n_do_advance_date_from=period_start,
                l10n_do_advance_date_to=eve,
            )
        version = employee.l10n_do_version_on(values["date_to"]) or (
            employee.l10n_do_version_on(start)
        )
        values["contract_id"] = version.id if version else False
        journal = (
            company.l10n_do_payroll_journal_id
            or (version and version.sudo().journal_id)
            or self.env["account.journal"]
            .sudo()
            .search(
                [("type", "=", "general"), ("company_id", "=", company.id)], limit=1
            )
        )
        if journal:
            values["journal_id"] = journal.id
        return values
