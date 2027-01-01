# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The classification of one week's worked time (R41-R46 of
specs/l10n_do_payroll_statutory_pay.md), with no database access.

Times are whole seconds from Monday 00:00 of the week, in the company's time
zone; the week ends on Sunday at 24:00 (R40). Every interval belongs to the day
it starts on, for the daily counts of R42, for the night shifts of R44 and for
the payslip period and hourly rate of R47 (our reading: a shift that crosses
midnight is the shift of the day it started). The kind of time of R41 is read
on the clock: the part of such a shift after midnight is holiday time when the
new day is a public holiday.

The numbers of the law (night time, the length of the weekly rest, the hours
from which the higher overtime tier applies, the night hours of a night shift)
are dated figures that the caller looks up and passes as ``Rules`` (R39); so is
the company's shift gap, which is not a legal number.

The result says which hours are overtime in each tier, which get the night
increase, which are holiday or weekly-rest time, and whether decisions D14, D15
and D26 change anything in this week; the caller looks them up only then (R42,
R44)."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

HOUR = 3600
DAY = 24 * HOUR
WEEK = 7 * DAY

WORK = "work"
HOLIDAY = "holiday"
REST = "rest"

HEX35 = "DO_HEX35"
HEX100 = "DO_HEX100"
NOCT = "DO_NOCT"
NOCT_HEX = "DO_NOCT_HEX"
FERIADO = "DO_FERIADO"
DESCANSO = "DO_DESCANSO"
CODES = (HEX35, HEX100, NOCT, NOCT_HEX, FERIADO, DESCANSO)


def hours(seconds):
    """Seconds as a Decimal number of hours, unrounded."""
    return Decimal(seconds) / Decimal(HOUR)


def quarter(day):
    """The first and last days of the calendar quarter of ``day``."""
    first = date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
    following = (
        date(first.year + 1, 1, 1)
        if first.month == 10
        else date(first.year, first.month + 3, 1)
    )
    return first, following - timedelta(days=1)


def seconds_of(hours_value):
    """A number of hours (a figure or a setting) in whole seconds."""
    return round(Decimal(str(hours_value)) * HOUR)


class Rules:
    """The numbers one week is classified with (R39), in seconds:
    ``night_from`` and ``night_to`` as the time of day night time starts and
    ends (CT art. 149), ``night_shift`` the night hours that make a shift a
    night shift (D15), ``weekly_rest`` the length of the weekly rest (CT art.
    163), ``high_tier_from`` the weekly hours beyond which overtime takes the
    higher tier (CT art. 203); and ``shift_gap``, the company's own setting
    under which two intervals of a day are one shift (not a legal number)."""

    __slots__ = (
        "night_from",
        "night_to",
        "night_shift",
        "weekly_rest",
        "high_tier_from",
        "shift_gap",
    )

    def __init__(
        self,
        night_from,
        night_to,
        night_shift,
        weekly_rest,
        high_tier_from,
        shift_gap,
    ):
        self.night_from = seconds_of(night_from) % DAY
        self.night_to = seconds_of(night_to) % DAY
        self.night_shift = seconds_of(night_shift)
        self.weekly_rest = seconds_of(weekly_rest)
        self.high_tier_from = seconds_of(high_tier_from)
        self.shift_gap = seconds_of(shift_gap)

    def is_night(self, moment):
        """Whether a time of day (seconds from midnight) is night time."""
        if self.night_from > self.night_to:
            return moment >= self.night_from or moment < self.night_to
        return self.night_from <= moment < self.night_to


def format_hours(value):
    """Hours in a message: 81, or 80.5 (two decimals at most)."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


class Piece:
    """A stretch of worked time of one interval, of one kind of time, all of
    it inside or all of it outside night time."""

    __slots__ = ("start", "end", "key", "day", "kind", "night", "tier", "surcharge")

    def __init__(self, start, end, key, day, kind, night):
        self.start = start
        self.end = end
        self.key = key
        self.day = day
        self.kind = kind
        self.night = night
        # DO_HEX35 or DO_HEX100 when the piece is overtime (R42, R43)
        self.tier = None
        # whether the night increase applies to it (R44)
        self.surcharge = False

    @property
    def seconds(self):
        return self.end - self.start

    def split(self, at):
        """Two pieces, cut at ``at``."""
        first = Piece(self.start, at, self.key, self.day, self.kind, self.night)
        second = Piece(at, self.end, self.key, self.day, self.kind, self.night)
        for piece in (first, second):
            piece.tier = self.tier
            piece.surcharge = self.surcharge
        return first, second

    def code(self):
        """The pay item of the piece's own hours, if any."""
        if self.kind == HOLIDAY:
            return FERIADO
        if self.kind == REST:
            return DESCANSO
        return self.tier

    def night_code(self):
        if not self.surcharge:
            return None
        return NOCT_HEX if self.tier else NOCT


def take_latest(pieces, seconds):
    """The latest ``seconds`` of ``pieces`` (split where needed), and the
    others."""
    taken, left = [], []
    remaining = seconds
    for piece in sorted(pieces, key=lambda p: p.start, reverse=True):
        if remaining <= 0:
            left.append(piece)
        elif piece.seconds <= remaining:
            taken.append(piece)
            remaining -= piece.seconds
        else:
            early, late = piece.split(piece.end - remaining)
            taken.append(late)
            left.append(early)
            remaining = 0
    return taken, left


class Week:
    """The classification of one week.

    ``monday`` is the week's first day; ``intervals`` is a list of
    ``(key, start, end)`` with naive local datetimes, already inside the week;
    ``schedule`` maps a weekday (0 for Monday) to the ``(hour_from, hour_to)``
    of its scheduled attendances; ``holidays`` is the set of the public
    holidays of the schedule; ``rules`` the numbers of R39."""

    def __init__(self, monday, intervals, schedule, holidays, rules):
        self.monday = monday
        self.rules = rules
        self.origin = datetime.combine(monday, time.min)
        self.holidays = set(holidays)
        self.intervals = sorted(
            (
                (key, self._seconds(start), self._seconds(end))
                for key, start, end in intervals
            ),
            key=lambda item: (item[1], item[2]),
        )
        self.intervals = [item for item in self.intervals if item[2] > item[1]]
        self.scheduled = {}
        rest_from = None
        for weekday in range(7):
            ranges = schedule.get(weekday, [])
            day_hours = sum(round((end - start) * HOUR) for start, end in ranges)
            if ranges:
                end = weekday * DAY + round(max(end for _s, end in ranges) * HOUR)
                rest_from = end if rest_from is None else max(rest_from, end)
            # Holidays on scheduled days shorten the week (R42).
            self.scheduled[weekday] = (
                0 if self.date(weekday) in self.holidays else day_hours
            )
        self.rest = (
            (rest_from, rest_from + rules.weekly_rest)
            if rest_from is not None
            else None
        )
        self.pieces = self._pieces()
        self._classify_overtime()

    # Time ---------------------------------------------------------------------

    def _seconds(self, moment):
        seconds = round((moment - self.origin).total_seconds())
        return min(max(seconds, 0), WEEK)

    def date(self, day):
        return self.monday + timedelta(days=day)

    def moment(self, seconds):
        return self.origin + timedelta(seconds=seconds)

    # Kinds of time (R41) --------------------------------------------------------

    def _boundaries(self):
        cuts = set()
        for day in range(8):
            cuts.update(
                (
                    day * DAY,
                    day * DAY + self.rules.night_to,
                    day * DAY + self.rules.night_from,
                )
            )
        if self.rest:
            cuts.update(self.rest)
        return sorted(cuts)

    def _kind(self, start):
        if self.rest and self.rest[0] <= start < self.rest[1]:
            # A holiday inside the weekly rest is weekly-rest time (R41.2).
            return REST
        if self.date(start // DAY) in self.holidays:
            return HOLIDAY
        return WORK

    def _night(self, start):
        return self.rules.is_night(start % DAY)

    def _pieces(self):
        cuts = self._boundaries()
        pieces = []
        for key, start, end in self.intervals:
            day = start // DAY
            points = [start] + [c for c in cuts if start < c < end] + [end]
            for begin, finish in zip(points, points[1:], strict=False):
                pieces.append(
                    Piece(
                        begin,
                        finish,
                        key,
                        day,
                        self._kind(begin),
                        self._night(begin),
                    )
                )
        return pieces

    # Overtime (R42, R43) ---------------------------------------------------------

    def work_seconds(self, day=None):
        return sum(
            p.seconds
            for p in self.pieces
            if p.kind == WORK and (day is None or p.day == day)
        )

    @property
    def scheduled_seconds(self):
        return sum(self.scheduled.values())

    def _classify_overtime(self):
        self.weekly_excess = max(self.work_seconds() - self.scheduled_seconds, 0)
        self.daily_excess = sum(
            max(self.work_seconds(day) - self.scheduled[day], 0) for day in range(7)
        )
        # D14 changes nothing unless the daily excess is the larger (R42).
        self.needs_d14 = self.daily_excess > self.weekly_excess

    def overtime_seconds(self, d14):
        if d14 == "diaria_y_semanal":
            return max(self.daily_excess, self.weekly_excess)
        return self.weekly_excess

    def _mark_overtime(self, d14):
        """Cut the pieces so that each is overtime of one tier or not (R42,
        R43): first each day's latest hours beyond its schedule, the latest of
        them when fewer are counted; then the week's latest remaining
        working-week hours; the latest of all beyond 68 hours are +100 %."""
        for piece in self.pieces:
            piece.tier = None
        count = self.overtime_seconds(d14)
        others = [p for p in self.pieces if p.kind != WORK]
        work = [p for p in self.pieces if p.kind == WORK]
        candidates, rest = [], []
        for day in range(7):
            of_day = [p for p in work if p.day == day]
            excess = max(sum(p.seconds for p in of_day) - self.scheduled[day], 0)
            taken, left = take_latest(of_day, excess)
            candidates += taken
            rest += left
        if count <= self.daily_excess:
            overtime, spare = take_latest(candidates, count)
            rest += spare
        else:
            more, rest = take_latest(rest, count - self.daily_excess)
            overtime = candidates + more
        above = min(max(self.work_seconds() - self.rules.high_tier_from, 0), count)
        top, lower = take_latest(overtime, above)
        for piece in top:
            piece.tier = HEX100
        for piece in lower:
            piece.tier = HEX35
        self.pieces = sorted(
            others + rest + top + lower, key=lambda p: (p.start, p.key)
        )

    # Night (R44) ---------------------------------------------------------------

    def shifts(self):
        """Lists of interval keys: one attendance interval, or intervals of the
        same day less than the company's shift gap apart (R44)."""
        groups = []
        last = {}
        for key, start, end in self.intervals:
            day = start // DAY
            previous = last.get(day)
            if previous and start - previous[1] < self.rules.shift_gap:
                previous[0].append(key)
                last[day] = (previous[0], max(previous[1], end))
            else:
                group = [key]
                groups.append(group)
                last[day] = (group, end)
        return groups

    def _shift_seconds(self):
        """(keys, worked seconds, night seconds) of each shift."""
        result = []
        for keys in self.shifts():
            pieces = [p for p in self.pieces if p.key in keys]
            result.append(
                (
                    keys,
                    sum(p.seconds for p in pieces),
                    sum(p.seconds for p in pieces if p.night),
                )
            )
        return result

    @property
    def needs_d15(self):
        """Whether the options of D15 give different hours for a shift."""
        for _keys, total, night in self._shift_seconds():
            by_hour = night
            by_shift = total if night >= self.rules.night_shift else 0
            if by_hour != by_shift:
                return True
        return False

    def _mark_night(self, d15):
        night_shifts = set()
        if d15 == "por_jornada":
            for keys, _total, night in self._shift_seconds():
                if night >= self.rules.night_shift:
                    night_shifts.update(keys)
        for piece in self.pieces:
            if d15 == "por_jornada":
                piece.surcharge = piece.key in night_shifts
            else:
                piece.surcharge = piece.night

    # Night on holiday and weekly-rest hours (D26) -------------------------------

    def needs_d26(self, d15=None, compensated=()):
        """Whether holiday hours, or weekly-rest hours not compensated by rest
        (their interval keys in ``compensated``), get the night increase by
        D15 (R44)."""
        self._mark_night(d15)
        return any(
            piece.surcharge
            and (
                piece.kind == HOLIDAY
                or (piece.kind == REST and piece.key not in compensated)
            )
            for piece in self.pieces
        )

    # Result ------------------------------------------------------------------

    def classify(self, d14=None, d15=None, d26=None):
        """The pieces with their tiers and night increase, for the options
        given (any may be None when the week does not need it). Holiday and
        weekly-rest hours keep the night increase only with D26
        ``con_aumento``."""
        self._mark_overtime(d14)
        self._mark_night(d15)
        if d26 != "con_aumento":
            for piece in self.pieces:
                if piece.kind in (HOLIDAY, REST):
                    piece.surcharge = False
        return self.pieces

    def rows(self, d14=None, d15=None, d26=None):
        """``{(day, key, kind, code): seconds}`` of every paid kind of hours."""
        rows = defaultdict(int)
        for piece in self.classify(d14, d15, d26):
            for code in (piece.code(), piece.night_code()):
                if code:
                    rows[(piece.day, piece.key, piece.kind, code)] += piece.seconds
        return dict(rows)
