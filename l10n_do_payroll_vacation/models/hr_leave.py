# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Vacation leaves (section D of specs/l10n_do_payroll_statutory_pay.md): their
days counted in working days with decision D18 (R53), their payment (R55), the
days they take from the regular payslips (R57) and their warnings (R60).

A paid vacation can still be shortened, refused or cancelled: the days paid and
not taken are kept as days paid in advance, and the next vacation the employee
is paid uses them first, so that no vacation day is paid twice (issue #344).
Days that a confirmed regular payslip already took out of the pay, or paid,
cannot change: that payslip is reversed first."""

from datetime import datetime, time, timedelta

from dateutil.relativedelta import relativedelta
from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec
from odoo.addons.l10n_do_payroll.models.paid_time import Schedule
from odoo.addons.l10n_do_payroll.models.statutory import format_days

ONE_DAY = timedelta(days=1)
HALF = dec("0.5")
ONE = dec("1")
SATURDAY = 5
# R60 (b): the first vacation of a service year lasts at least a week.
WEEK = 7
# R60 (c): minors take their vacation in one piece.
ADULT_AGE = 18
# The fields whose change moves the days a vacation takes from the pay (R57).
DAY_FIELDS = {
    "request_date_from",
    "request_date_to",
    "date_from",
    "date_to",
    "state",
    "employee_id",
    "holiday_status_id",
}
ACTIVE_STATES = ("confirm", "validate1", "validate")


def days_between(start, end):
    day = start
    while day <= end:
        yield day
        day += ONE_DAY


def public_holidays(calendar, start, end):
    """The days from ``start`` to ``end`` that are public holidays of the
    schedule (H3 R5): company-wide time off of the schedule, or of every
    schedule, that covers the day's noon in the schedule's time zone."""
    if not calendar or start > end:
        return set()
    zone = timezone(calendar.tz or "UTC")

    def noon(day):
        moment = zone.localize(datetime.combine(day, time(12)))
        return moment.astimezone(utc).replace(tzinfo=None)

    leaves = (
        calendar.env["resource.calendar.leaves"]
        .sudo()
        .search(
            [
                ("resource_id", "=", False),
                ("calendar_id", "in", [calendar.id, False]),
                ("date_from", "<=", noon(end)),
                ("date_to", ">=", noon(start)),
            ]
        )
    )
    if not leaves:
        return set()
    return {
        day
        for day in days_between(start, end)
        if any(leave.date_from <= noon(day) <= leave.date_to for leave in leaves)
    }


class VacationDays:
    """R53: the vacation days of a schedule: working days, no Sundays (no
    scheduled hours) and no public holidays; a Saturday shorter than the other
    days counts as decision D18 says."""

    def __init__(self, calendar):
        self.calendar = calendar
        self.schedule = Schedule(calendar)
        longest = ZERO
        start = datetime(2026, 1, 5).date()  # a Monday: the week's days in order
        for offset in range(SATURDAY):
            longest = max(longest, self.schedule.hours(start + timedelta(offset)))
        self.longest = longest
        self._holidays = {}

    def holidays(self, start, end):
        key = (start, end)
        if key not in self._holidays:
            self._holidays[key] = public_holidays(self.calendar, start, end)
        return self._holidays[key]

    def short_saturday(self, day):
        hours = self.schedule.hours(day)
        return day.weekday() == SATURDAY and ZERO < hours < self.longest

    def days(self, start, end):
        """(day, scheduled hours, short Saturday) of each vacation day."""
        holidays = self.holidays(start, end)
        result = []
        for day in days_between(start, end):
            hours = self.schedule.hours(day)
            if not hours or day in holidays:
                continue
            result.append((day, hours, self.short_saturday(day)))
        return result

    @staticmethod
    def weight(short, d18):
        return HALF if short and d18 == "medio_dia" else ONE

    def count(self, start, end, d18):
        return sum(
            (self.weight(short, d18) for _d, _h, short in self.days(start, end)), ZERO
        )

    def end_date(self, start, days, d18, limit=366):
        """The last day of a vacation of ``days`` days from ``start``."""
        total = ZERO
        day = start
        for _index in range(limit):
            if day not in self.holidays(day, day):
                hours = self.schedule.hours(day)
                if hours:
                    total += self.weight(self.short_saturday(day), d18)
                    if total >= dec(days):
                        return day
            day += ONE_DAY
        return None


class HrLeave(models.Model):
    _inherit = "hr.leave"

    l10n_do_vacation = fields.Boolean(
        related="holiday_status_id.l10n_do_vacation", string="Dominican vacation"
    )
    l10n_do_vacation_payslip_id = fields.Many2one(
        "hr.payslip",
        string="Paid by",
        readonly=True,
        copy=False,
        index=True,
        ondelete="set null",
        help="The payslip that pays this vacation.",
    )
    l10n_do_vacation_pay_date = fields.Date(
        string="Vacation pay date", readonly=True, copy=False
    )
    l10n_do_vacation_paid = fields.Boolean(
        string="Vacation paid",
        compute="_compute_l10n_do_vacation_paid",
        help="The payslip that pays the vacation is confirmed and not reversed.",
    )
    l10n_do_vacation_payable = fields.Boolean(
        string="Vacation to pay", compute="_compute_l10n_do_vacation_paid"
    )
    l10n_do_vacation_days_paid = fields.Float(
        string="Days paid",
        digits=(16, 2),
        readonly=True,
        copy=False,
        help="The days of this vacation its payslip pays.",
    )
    l10n_do_vacation_days_credit = fields.Float(
        string="Days paid before",
        digits=(16, 2),
        readonly=True,
        copy=False,
        help="Days of this vacation that an earlier vacation pay already paid, "
        "because that vacation was shortened or cancelled after it was paid.",
    )
    l10n_do_vacation_daily_rate = fields.Float(
        string="Daily rate of the vacation", digits=(16, 6), readonly=True, copy=False
    )
    l10n_do_vacation_amount = fields.Float(
        string="Vacation pay", digits="Payroll", readonly=True, copy=False
    )
    l10n_do_vacation_warnings = fields.Text(
        string="Vacation warnings", compute="_compute_l10n_do_vacation_warnings"
    )
    l10n_do_vacation_approved_from = fields.Date(
        string="Approved from",
        readonly=True,
        copy=False,
        help="First day of the vacation when it was last approved.",
    )
    l10n_do_vacation_approved_to = fields.Date(
        string="Approved until",
        readonly=True,
        copy=False,
        help="Last day of the vacation when it was last approved.",
    )

    # Payment ----------------------------------------------------------------------

    def _l10n_do_payment_counts(self):
        """Whether the payslip linked to the vacation pays it: it is not
        cancelled, reversed or a refund."""
        self.ensure_one()
        slip = self.sudo().l10n_do_vacation_payslip_id
        return bool(
            slip
            and slip.state != "cancel"
            and not slip.credit_note
            and not slip.l10n_do_reversed
        )

    @api.depends(
        "state",
        "holiday_status_id",
        "l10n_do_vacation_payslip_id.state",
        "l10n_do_vacation_payslip_id.l10n_do_reversed",
    )
    def _compute_l10n_do_vacation_paid(self):
        for leave in self:
            counts = leave._l10n_do_payment_counts()
            leave.l10n_do_vacation_paid = (
                counts and leave.sudo().l10n_do_vacation_payslip_id.state == "done"
            )
            leave.l10n_do_vacation_payable = (
                leave.holiday_status_id.l10n_do_vacation
                and leave.state == "validate"
                and not counts
            )

    def _l10n_do_taken(self):
        """Whether the vacation still takes its days (not refused or
        cancelled)."""
        self.ensure_one()
        return self.state in ACTIVE_STATES

    # R53: days ----------------------------------------------------------------------

    def _l10n_do_vacation_calendar(self):
        self.ensure_one()
        return (
            self.resource_calendar_id
            or self.employee_id.sudo().resource_calendar_id
            or self.employee_id.sudo().company_id.resource_calendar_id
        )

    def _l10n_do_vacation_counter(self):
        return VacationDays(self._l10n_do_vacation_calendar())

    def _l10n_do_needs_d18(self):
        """D18 is needed when the vacation includes a Saturday shorter than the
        schedule's other days."""
        self.ensure_one()
        counter = self._l10n_do_vacation_counter()
        return any(
            short
            for _d, _h, short in counter.days(
                self.request_date_from, self.request_date_to
            )
        )

    def _l10n_do_d18(self, collector=None):
        """The option of D18 for the vacation, None when it is not needed. With
        no answer: recorded in ``collector``, or raised (D-E4) without one."""
        self.ensure_one()
        if not self._l10n_do_needs_d18():
            return None
        company = self.employee_id.sudo().company_id or self.env.company
        return self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
            "D18", self.request_date_from, company, collector=collector
        )

    def _l10n_do_d18_quiet(self):
        """D18 without stopping: None when unanswered."""
        self.ensure_one()
        company = self.employee_id.sudo().company_id or self.env.company
        decision = self.env["l10n_do.payroll.decision"].sudo()
        found = decision.search([("code", "=", "D18")], limit=1)
        answer = found._answer_in_force(self.request_date_from, company)
        return answer.option_id.code if answer else None

    def l10n_do_vacation_days(self, date_from=None, date_to=None):
        """R53: the vacation days of the leave from ``date_from`` to ``date_to``
        (the whole leave by default), with D18 for a short Saturday."""
        self.ensure_one()
        start = max(self.request_date_from, date_from or self.request_date_from)
        end = min(self.request_date_to, date_to or self.request_date_to)
        if start > end:
            return ZERO
        d18 = self._l10n_do_d18_quiet() if self._l10n_do_needs_d18() else None
        return self._l10n_do_vacation_counter().count(start, end, d18)

    def l10n_do_vacation_days_by_month(self):
        """R57: the vacation days of each calendar month the leave touches, as
        {first day of the month: days}."""
        self.ensure_one()
        result = {}
        month = self.request_date_from.replace(day=1)
        while month <= self.request_date_to:
            end = month + relativedelta(months=1) - ONE_DAY
            result[month] = self.l10n_do_vacation_days(month, end)
            month = end + ONE_DAY
        return result

    def _get_durations(self, check_leave_type=True, resource_calendar=None):
        """R53: a vacation lasts its working days, public holidays excluded, a
        short Saturday counting as D18 says; its hours are the scheduled hours
        of those days. Other leave types keep Community's count."""
        result = super()._get_durations(
            check_leave_type=check_leave_type, resource_calendar=resource_calendar
        )
        for leave in self:
            if not (
                leave.holiday_status_id.l10n_do_vacation
                and leave.employee_id
                and leave.request_date_from
                and leave.request_date_to
            ):
                continue
            needs = leave._l10n_do_needs_d18()
            d18 = leave._l10n_do_d18_quiet() if needs else None
            if needs and not d18:
                continue  # stopped by the constraint below (D-E4)
            counter = leave._l10n_do_vacation_counter()
            days = counter.days(leave.request_date_from, leave.request_date_to)
            result[leave.id] = (
                float(sum((counter.weight(s, d18) for _d, _h, s in days), ZERO)),
                float(sum((hours for _d, hours, _s in days), ZERO)),
            )
        return result

    @api.constrains("request_date_from", "request_date_to", "holiday_status_id")
    def _check_l10n_do_vacation_d18(self):
        """R53, R10: a vacation with a short Saturday waits for D18."""
        for leave in self:
            if leave.holiday_status_id.l10n_do_vacation and leave.employee_id:
                leave._l10n_do_d18()

    def _l10n_do_days_kept(self, date_from, date_to):
        """R53, R57: a vacation takes no public holiday from the pay: the
        monthly salary pays it as paid rest."""
        kept = super()._l10n_do_days_kept(date_from, date_to)
        if self.holiday_status_id.l10n_do_vacation:
            start = max(date_from, self.request_date_from)
            end = min(date_to, self.request_date_to)
            kept |= public_holidays(self._l10n_do_vacation_calendar(), start, end)
        return kept

    # R57: days that confirmed regular payslips settled ----------------------------

    def _l10n_do_pay_days(self):
        """The days this vacation takes from the regular pay now."""
        self.ensure_one()
        if not (
            self.holiday_status_id.l10n_do_vacation
            and self.state == "validate"
            and self.request_date_from
            and self.request_date_to
        ):
            return set()
        kept = self._l10n_do_days_kept(self.request_date_from, self.request_date_to)
        return set(days_between(self.request_date_from, self.request_date_to)) - kept

    def _l10n_do_settled_payslips(self, days):
        """The employee's confirmed regular Dominican payslips, not reversed,
        whose period holds one of ``days``."""
        self.ensure_one()
        if not days:
            return self.env["hr.payslip"]
        return (
            self.env["hr.payslip"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "regular"),
                    ("date_from", "<=", max(days)),
                    ("date_to", ">=", min(days)),
                ]
            )
            .filtered(
                lambda slip: any(slip.date_from <= day <= slip.date_to for day in days)
            )
        )

    def _l10n_do_approved_days(self):
        """The days the vacation took from the regular pay when it was last
        approved."""
        self.ensure_one()
        if not self.l10n_do_vacation_approved_from:
            return self._l10n_do_pay_days()
        start = self.l10n_do_vacation_approved_from
        end = self.l10n_do_vacation_approved_to
        return set(days_between(start, end)) - self._l10n_do_days_kept(start, end)

    def write(self, vals):
        """Days that a confirmed regular payslip already took out of the pay
        cannot move. A vacation is changed in Community by sending it back to
        approval, editing it and approving it again, so the check compares the
        days of the last approval with the days when the vacation is approved,
        refused or cancelled again."""
        # Issue #344, question 2 (as built): the change is refused rather than
        # corrected on a later payslip.
        if not DAY_FIELDS & set(vals) or self.env.context.get("l10n_do_vacation_sync"):
            return super().write(vals)
        vacations = self.filtered(
            lambda leave: leave.holiday_status_id.l10n_do_vacation
        )
        before = {
            leave.id: leave._l10n_do_approved_days()
            for leave in vacations
            if leave.l10n_do_vacation_approved_from or leave.state == "validate"
        }
        res = super().write(vals)
        for leave in vacations | self.filtered(
            lambda leave: leave.holiday_status_id.l10n_do_vacation
        ):
            if leave.state in ("confirm", "validate1"):
                continue
            changed = before.get(leave.id, set()) ^ leave._l10n_do_pay_days()
            settled = leave._l10n_do_settled_payslips(changed)
            if settled:
                raise UserError(
                    self.env._(
                        "The vacation of %(employee)s changes days of periods "
                        "whose regular payslip is confirmed: %(payslips)s. "
                        "Reverse those payslips first.",
                        employee=leave.employee_id.name,
                        payslips=", ".join(
                            settled.mapped(lambda slip: slip._l10n_do_label())
                        ),
                    )
                )
            approved = leave.state == "validate"
            leave.with_context(l10n_do_vacation_sync=True).write(
                {
                    "l10n_do_vacation_approved_from": approved
                    and leave.request_date_from,
                    "l10n_do_vacation_approved_to": approved and leave.request_date_to,
                }
            )
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_l10n_do_paid(self):
        for leave in self:
            if leave._l10n_do_payment_counts():
                raise UserError(
                    self.env._(
                        "The vacation of %(employee)s is paid by %(payslip)s: refuse "
                        "or cancel it instead of deleting it.",
                        employee=leave.employee_id.name,
                        payslip=leave.l10n_do_vacation_payslip_id._l10n_do_label(),
                    )
                )

    # R55: "Pagar vacaciones" --------------------------------------------------------

    def action_l10n_do_pay_vacation(self):
        """R55: the form that pays the vacation."""
        self.ensure_one()
        self._l10n_do_check_payable()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Pay vacation"),
            "res_model": "l10n_do.payroll.vacation.pay",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_leave_id": self.id},
        }

    def _l10n_do_check_payable(self):
        """R55: an approved vacation, paid once."""
        self.ensure_one()
        if not self.holiday_status_id.l10n_do_vacation:
            raise UserError(self.env._("Only a vacation can be paid as a vacation."))
        if self.state != "validate":
            raise UserError(
                self.env._(
                    "The vacation of %(employee)s is not approved yet.",
                    employee=self.employee_id.name,
                )
            )
        if self._l10n_do_payment_counts():
            raise UserError(
                self.env._(
                    "The vacation of %(employee)s from %(date)s is already paid by "
                    "%(payslip)s.",
                    employee=self.employee_id.name,
                    date=self.request_date_from.strftime("%d/%m/%Y"),
                    payslip=self.sudo().l10n_do_vacation_payslip_id._l10n_do_label(),
                )
            )

    def _l10n_do_late_message(self, pay_date):
        """V-W1 when ``pay_date`` is after the day before the vacation (CT art.
        181), else None."""
        self.ensure_one()
        if pay_date and pay_date < self.request_date_from:
            return None
        return self.env._(
            "The vacation of %(employee)s starts on %(date)s; it is paid at the "
            "latest the day before (Labour Code art. 181).",
            employee=self.employee_id.name,
            date=self.request_date_from.strftime("%d/%m/%Y"),
        )

    # R60 (b), (c): warnings ---------------------------------------------------------

    @api.depends(
        "request_date_from",
        "request_date_to",
        "employee_id",
        "holiday_status_id",
        "number_of_days",
        "state",
    )
    def _compute_l10n_do_vacation_warnings(self):
        for leave in self:
            messages = []
            if (
                leave.holiday_status_id.l10n_do_vacation
                and leave.employee_id
                and leave.request_date_from
                and leave.request_date_to
            ):
                messages = [
                    f"{code}: {message}" for code, message in leave._l10n_do_warnings()
                ]
            leave.l10n_do_vacation_warnings = "\n".join(messages) or False

    def _l10n_do_service_year_of(self, day):
        """The service year in progress on ``day``: (start, end) between two
        anniversaries of the service start (R3), or None."""
        # Issue #344, question 6 (as built): this reading of the service year.
        self.ensure_one()
        employee = self.employee_id.sudo()
        version = employee.l10n_do_version_on(day)
        if not version:
            return None
        start = version.l10n_do_service_start()
        years = relativedelta(day, start).years
        first = start + relativedelta(years=years)
        return first, start + relativedelta(years=years + 1) - ONE_DAY

    def _l10n_do_warnings(self):
        """(code, message) of the warnings of R60 (b) and (c) and, for an
        approved vacation that has started unpaid, V-W1."""
        self.ensure_one()
        warnings = []
        employee = self.employee_id.sudo()
        start, end = self.request_date_from, self.request_date_to
        others = self.sudo().search(
            [
                ("id", "not in", self.ids),
                ("employee_id", "=", employee.id),
                ("holiday_status_id.l10n_do_vacation", "=", True),
                ("state", "in", ACTIVE_STATES),
            ]
        )
        year = self._l10n_do_service_year_of(start)
        if year:
            earlier = others.filtered(
                lambda leave: year[0] <= leave.request_date_from <= year[1]
                and leave.request_date_from < start
            )
            if not earlier and (end - start).days + 1 < WEEK:
                warnings.append(
                    (
                        "V-W3",
                        self.env._(
                            "The first vacation of the service year lasts less than "
                            "a week (Labour Code art. 177)."
                        ),
                    )
                )
        birthday = employee.birthday
        if birthday and relativedelta(start, birthday).years < ADULT_AGE:
            balance = employee.l10n_do_vacation_balance(start, exclude=self)
            if balance > dec(self.number_of_days):
                warnings.append(
                    (
                        "V-W4",
                        self.env._(
                            "%(employee)s is a minor and their vacation cannot be "
                            "split (Labour Code art. 177).",
                            employee=employee.name,
                        ),
                    )
                )
        # Issue #344, question 4 (as built): V-W1 on the leave form too.
        if (
            self.state == "validate"
            and not self._l10n_do_payment_counts()
            and fields.Date.context_today(self) >= start
        ):
            warnings.append(("V-W1", self._l10n_do_late_message(None)))
        return warnings

    def _l10n_do_period_label(self):
        """How lists name the vacation: its dates and days."""
        self.ensure_one()
        return self.env._(
            "%(start)s to %(end)s (%(days)s days)",
            start=self.request_date_from.strftime("%d/%m/%Y"),
            end=self.request_date_to.strftime("%d/%m/%Y"),
            days=format_days(self.number_of_days),
        )
