# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The paid time of a period (section H of specs/l10n_do_payroll.md, R61-R66).

A period (a month, or a fortnight) is cut into the parts each version of the
employee covers while employed. For each day of a part, the scheduled hours are
those of the version's working schedule, public holidays included (they are paid
rest, CT art. 165). The leave types of R64 then take time away from the day:
unpaid leave always, sick leave as D3 says, maternity leave as D4 says. The
measures of each part are those the three methods of D1 need: hours, calendar
days, and working days on 23.83 (Monday to Friday 1, Saturday 0.5)."""

from datetime import timedelta
from decimal import Decimal

from .engine import ZERO, dec

ONE = Decimal("1")
# D1 dias_2383: Monday to Friday count 1, Saturday 0.5, Sunday nothing.
DAY_WEIGHTS = {0: ONE, 1: ONE, 2: ONE, 3: ONE, 4: ONE, 5: Decimal("0.5"), 6: ZERO}
UNPAID = "DO_LV"
SICK = "DO_LD"
MATERNITY = "DO_LM"
LEAVE_CODES = (UNPAID, SICK, MATERNITY)
# Sick leave with D3 = tres_dias: the employer pays the first three calendar days
# of each leave.
SICK_DAYS_PAID = 3


def days(start, end):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


class Schedule:
    """The attendances of a working schedule, by day (lunch excluded)."""

    def __init__(self, calendar):
        self.calendar = calendar
        self._ranges = {}

    def ranges(self, day):
        """(hour from, hour to, day period) of the attendances of ``day``."""
        calendar = self.calendar
        if not calendar:
            return []
        week_type = 0
        if calendar.two_weeks_calendar:
            week_type = int(
                calendar.env["resource.calendar.attendance"].get_week_type(day)
            )
        key = (day.weekday(), week_type)
        if key not in self._ranges:
            self._ranges[key] = [
                (dec(a.hour_from), dec(a.hour_to), a.day_period)
                for a in calendar.attendance_ids
                if a.day_period != "lunch"
                and not a.display_type
                and int(a.dayofweek) == day.weekday()
                and (not calendar.two_weeks_calendar or int(a.week_type) == week_type)
            ]
        return self._ranges[key]

    def hours(self, day):
        return sum((end - start for start, end, _period in self.ranges(day)), ZERO)


class Part:
    """The days of a period one version covers while the employee is employed,
    with what leave takes away from each day."""

    def __init__(self, version, start, end, frame_start, frame_end):
        self.version = version
        self.start = start
        self.end = end
        self.schedule = Schedule(version.resource_calendar_id)
        self.frame_hours = sum(
            (self.schedule.hours(day) for day in days(frame_start, frame_end)), ZERO
        )
        self.frame_days = Decimal((frame_end - frame_start).days + 1)
        # Measures: paid and maternity-half time, in hours, calendar days and
        # working days on 23.83.
        self.hours = self.calendar_days = self.working_days = ZERO
        self.maternity_hours = self.maternity_calendar_days = ZERO
        self.maternity_working_days = ZERO
        self.reduced = False

    def measure(self, leaves, d3, d4):
        # Days inside a leave that it does not take from the pay: none for the
        # leave types of R64; a module's own type can keep some (the public
        # holidays inside a vacation, R53 of the statutory pay spec).
        kept = {
            leave.id: leave._l10n_do_days_kept(self.start, self.end) for leave in leaves
        }
        for day in days(self.start, self.end):
            scheduled = self.schedule.hours(day)
            reduced, maternity = self._taken(day, scheduled, leaves, d3, d4, kept)
            paid = ONE - reduced
            weight = DAY_WEIGHTS[day.weekday()]
            self.hours += scheduled * paid
            self.calendar_days += paid
            self.working_days += weight * paid
            self.maternity_hours += scheduled * maternity
            self.maternity_calendar_days += maternity
            self.maternity_working_days += weight * maternity
            self.reduced = self.reduced or reduced > ZERO
        return self

    def _taken(self, day, scheduled, leaves, d3, d4, kept=None):
        """The part of ``day`` (0 to 1) that leave takes away from the pay, and
        the part paid at half as maternity leave (R63, R65, R66)."""
        reduced = maternity = ZERO
        kept = kept or {}
        for leave in leaves:
            if not leave.request_date_from <= day <= leave.request_date_to:
                continue
            if day in kept.get(leave.id, ()):
                continue
            code = leave.holiday_status_id.l10n_do_work_entry_code
            if code == SICK:
                if d3 == "completo":
                    continue
                first_unpaid = leave.request_date_from + timedelta(days=SICK_DAYS_PAID)
                if d3 == "tres_dias" and day < first_unpaid:
                    continue
            elif code == MATERNITY and d4 == "completo":
                continue
            share = self._share(leave, day, scheduled)
            reduced += share
            if code == MATERNITY and d4 == "mitad":
                maternity += share
        reduced = min(reduced, ONE)
        return reduced, min(maternity, reduced)

    def _share(self, leave, day, scheduled):
        """The part of ``day`` the leave covers: by its hours when it is taken by
        hours or half days, the whole day otherwise."""
        ranges = self.schedule.ranges(day)
        if leave.request_unit_hours:
            start, end = dec(leave.request_hour_from), dec(leave.request_hour_to)
            covered = sum(
                (max(ZERO, min(end, to) - max(start, frm)) for frm, to, _p in ranges),
                ZERO,
            )
        elif leave.request_unit_half and (
            (day == leave.request_date_from and leave.request_date_from_period == "pm")
            or (day == leave.request_date_to and leave.request_date_to_period == "am")
        ):
            if day == leave.request_date_from and day == leave.request_date_to:
                periods = {
                    "am": {"morning"},
                    "pm": {"afternoon"},
                }[leave.request_date_from_period]
                if leave.request_date_to_period != leave.request_date_from_period:
                    periods = {"morning", "afternoon"}
            elif day == leave.request_date_from:
                periods = {"afternoon"}
            else:
                periods = {"morning"}
            covered = sum(
                (to - frm for frm, to, period in ranges if period in periods), ZERO
            )
        else:
            return ONE
        if not scheduled:
            return ZERO
        return min(covered / scheduled, ONE)


def parts(employee, start, end):
    """The parts of [start, end] covered by each of the employee's versions while
    employed, oldest first (R61, R62)."""
    employee = employee.sudo()
    result = []
    versions = employee._get_versions_with_contract_overlap_with_period(start, end)
    for version in versions.sorted("date_version"):
        part_start = max(start, version.date_start)
        part_end = min(end, version.date_end or end)
        if part_start <= part_end:
            result.append(Part(version, part_start, part_end, start, end))
    return result


def leaves(employee, start, end):
    """The employee's approved leave of the types of R64 that touches the
    period, and of the types other modules add
    (``hr.leave.type._l10n_do_paid_time_codes``)."""
    codes = employee.env["hr.leave.type"]._l10n_do_paid_time_codes()
    return (
        employee.env["hr.leave"]
        .sudo()
        .search(
            [
                ("employee_id", "=", employee.id),
                ("state", "=", "validate"),
                ("holiday_status_id.l10n_do_work_entry_code", "in", codes),
                ("request_date_from", "<=", end),
                ("request_date_to", ">=", start),
            ]
        )
    )
