# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Vacation leaves (section D of specs/l10n_do_payroll_statutory_pay.md): their
days counted in working days with decision D18 (R53) and their warnings
(R60)."""

from datetime import datetime, time, timedelta

from dateutil.relativedelta import relativedelta
from pytz import timezone, utc

from odoo import api, fields, models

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
    l10n_do_vacation_warnings = fields.Text(
        string="Vacation warnings", compute="_compute_l10n_do_vacation_warnings"
    )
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
        """R53: the vacation days of each calendar month the leave touches, as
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
        """(code, message) of the warnings of R60 (b) and (c)."""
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
