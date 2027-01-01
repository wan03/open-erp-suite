# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The shared definitions of section A of
specs/l10n_do_payroll_statutory_pay.md that need no database: service (R3),
the proportional parts (R7) and how values are shown (R13).

The Christmas, overtime, vacation and termination modules use them by name;
readme/DESCRIPTION.md lists them. Daily and hourly values stay unrounded
(Decimal); only the amount that uses them is rounded, half up to the cent."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from dateutil.relativedelta import relativedelta

from .engine import ZERO, dec, money

SIX_DECIMALS = Decimal("0.000001")
TWO_DECIMALS = Decimal("0.01")
ONE_DAY = timedelta(days=1)
# R7.3 and R7.4: the limits of art. 80 ordinals 1 and 2, in months.
FIRST_LIMIT = 3
SECOND_LIMIT = 6
# R7.2, CT art. 180: more than 5 months of the service year in progress gives
# 6 days, ... more than 11 gives 12.
VACATION_SCALE = tuple((months, months + 1) for months in range(11, 4, -1))


def decimal(value):
    """A Decimal of a number, a Fraction included."""
    if isinstance(value, Fraction):
        return Decimal(value.numerator) / Decimal(value.denominator)
    return dec(value)


def anniversary(start, years=0, months=0):
    """``start`` moved by whole years and months; a day its month lacks becomes
    the month's last day, so that a start on 29 February has its anniversaries
    on 28 February in other years (R3)."""
    return start + relativedelta(years=years, months=months)


@dataclass(frozen=True)
class Service:
    """Service from ``start`` to ``end``, both days included, in completed
    years, then completed months, then days (R3)."""

    start: date
    end: date
    years: int
    months: int
    days: int

    @property
    def total_months(self):
        """The completed months of service, the years included."""
        return self.years * 12 + self.months

    def exactly(self, months):
        """Whether the service is exactly ``months`` months: end = start +
        months - 1 day."""
        return self.total_months == months and not self.days

    def more_than(self, months):
        """Whether the service is ``months`` months and at least one day
        more."""
        return more_than(self.total_months, self.days, months)

    def at_least(self, months):
        return self.total_months >= months


def more_than(months, days, limit):
    """Whether ``months`` and ``days`` are more than ``limit`` months: the
    limit and at least one more day (R3)."""
    return months > limit or (months == limit and days > 0)


def service(start, end):
    """R3: Y is the largest number with start + Y years - 1 day <= end; the
    months likewise from start + Y years; the rest are days."""
    if end < start:
        return Service(start, end, 0, 0, 0)
    years = end.year - start.year
    while years > 0 and anniversary(start, years) - ONE_DAY > end:
        years -= 1
    while anniversary(start, years + 1) - ONE_DAY <= end:
        years += 1
    base = anniversary(start, years)
    months = 0
    while anniversary(base, months=months + 1) - ONE_DAY <= end:
        months += 1
    days = (end - anniversary(base, months=months)).days + 1
    return Service(start, end, years, months, days)


# R7: proportional parts -----------------------------------------------------------


def vacation_proportional_days(service_):
    """R7.2, CT art. 180: the vacation days of the service year in progress
    (the months and days beyond the completed years): more than 5 months
    gives 6 days, ... more than 11 gives 12; less, none. Whether the scale
    applies is the vacation module's decision D20."""
    for limit, days in VACATION_SCALE:
        if more_than(service_.months, service_.days, limit):
            return days
    return 0


def _fraction_days(months, days, decide, low, high, first_limit_doubt=True):
    """The days of a fraction of a year: ``low`` over 3 months, ``high`` over
    6; at exactly 6 months (and 3 when ``first_limit_doubt``) the ranges of
    art. 80 overlap and decision D21 chooses (``mayor``: the larger)."""
    if months == SECOND_LIMIT and not days:
        return high if decide("D21") == "mayor" else low
    if more_than(months, days, SECOND_LIMIT):
        return high
    if months == FIRST_LIMIT and not days:
        if first_limit_doubt and decide("D21") == "mayor":
            return low
        return 0
    if more_than(months, days, FIRST_LIMIT):
        return low
    return 0


def severance_fraction_days(service_, decide):
    """R7.3, CT art. 80 last paragraphs: the severance days of the fraction
    of a year beyond the completed years: 6 days over 3 months, 13 over 6;
    at exactly 3 or 6 months, decision D21. ``decide(code)`` returns the
    option of a decision (None when unanswered); it is called only when the
    decision is needed."""
    return _fraction_days(service_.months, service_.days, decide, 6, 13)


def assistance_fraction_days(service_, decide):
    """R7.4, decision D23: the economic-assistance days of the fraction of a
    year beyond the completed years. D23 is needed only when the fraction is
    more than 3 months; with ``fraccion_por_analogia`` a fraction over 3
    months pays 5 days and over 6 months 10 days, D21 deciding at exactly 6
    months as for severance; with ``solo_anios_completos``, none.

    TODO(#334 question 2): at exactly 3 months D23 is not asked (it is
    needed "over 3 months") and nothing is paid."""
    if not more_than(service_.months, service_.days, FIRST_LIMIT):
        return 0
    if decide("D23") != "fraccion_por_analogia":
        return 0
    return _fraction_days(
        service_.months, service_.days, decide, 5, 10, first_limit_doubt=False
    )


def amount(days, value):
    """Days (or hours) × a daily (or hourly) value, rounded to the cent: the
    only rounding of a daily value (R13; survey Example F)."""
    return money(decimal(days) * decimal(value))


# R13: how values are shown -------------------------------------------------------


def format_rate(value):
    """A daily or hourly value with six decimals: 2,517.834662."""
    return f"{decimal(value).quantize(SIX_DECIMALS, rounding=ROUND_HALF_UP):,.6f}"


def format_days(value):
    """Days with up to two decimals: 14, 10.5, 0.33."""
    text = f"{decimal(value).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP):,.2f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_hours(value):
    """Hours with two decimals: 8.00."""
    return f"{decimal(value).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP):,.2f}"


def format_amount(value):
    """An amount to the cent: 70,499.37."""
    return f"{money(value):,.2f}"


def format_month(day):
    """A month as the messages name it: 03/2026."""
    return f"{day.month:02d}/{day.year}"


@dataclass(frozen=True)
class AverageDailyWage:
    """R4: the average daily wage of the window ending on T, unrounded, with
    what it is made of."""

    window_start: date
    window_end: date
    ordinary_salary: Decimal
    months: Fraction
    value: Decimal


@dataclass(frozen=True)
class ChristmasPart:
    """R7.1: the year's ordinary salary up to the end of the contract or of
    the year, and its twelfth, rounded to the cent."""

    year: int
    date_from: date
    date_to: date
    ordinary_salary: Decimal
    amount: Decimal


__all__ = [
    "ZERO",
    "AverageDailyWage",
    "ChristmasPart",
    "Service",
    "amount",
    "anniversary",
    "assistance_fraction_days",
    "format_amount",
    "format_days",
    "format_hours",
    "format_month",
    "format_rate",
    "more_than",
    "service",
    "severance_fraction_days",
    "vacation_proportional_days",
]
