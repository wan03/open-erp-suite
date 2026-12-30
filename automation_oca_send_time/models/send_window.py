# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sending-window arithmetic (spec section D, R61 and R63).

Pure functions on naive UTC datetimes, as Odoo stores them, and ``pytz``
time zones (the IANA database Community already uses).
"""

from collections import Counter
from datetime import datetime, time, timedelta

import pytz

DAY_MINUTES = 24 * 60


def to_local(tz, moment):
    """The wall-clock time in ``tz`` of a naive UTC datetime."""
    return pytz.utc.localize(moment).astimezone(tz).replace(tzinfo=None)


def to_utc(tz, local):
    """The naive UTC datetime of a wall-clock time in ``tz``.

    A wall-clock time that occurs twice (clocks go back) is its first
    occurrence. One that does not exist (clocks jump forward) is taken as the
    first valid moment after it: the instant the clocks jump (R61).
    """
    try:
        aware = tz.localize(local, is_dst=None)
    except pytz.AmbiguousTimeError:
        aware = tz.localize(local, is_dst=True)
    except pytz.NonExistentTimeError:
        return _gap_end(tz, local)
    return aware.astimezone(pytz.utc).replace(tzinfo=None)


def _gap_end(tz, local):
    """The first UTC instant whose wall-clock time in ``tz`` is at or after
    ``local``, a wall-clock time inside a gap."""
    candidates = [
        tz.localize(local, is_dst=flag).astimezone(pytz.utc).replace(tzinfo=None)
        for flag in (True, False)
    ]
    low, high = min(candidates), max(candidates)
    # The jump lies between the two readings of ``local``; seconds suffice.
    while high - low > timedelta(seconds=1):
        middle = low + (high - low) / 2
        middle = middle.replace(microsecond=0)
        if to_local(tz, middle) >= local:
            high = middle
        else:
            low = middle
    return high


def first_in_window(moment, tz, weekdays, start_minute, end_minute):
    """The first moment at or after ``moment`` (naive UTC) that lies on one of
    ``weekdays`` (0 is Monday) between ``start_minute`` and ``end_minute``
    (minutes after local midnight, end excluded, at most 24 hours), in
    ``tz`` (R61).

    :return: a naive UTC datetime, or None when no weekday is allowed or the
      window is empty
    """
    if not weekdays or start_minute >= end_minute:
        return None
    first_day = to_local(tz, moment).date()
    # A window of the previous day ends at local midnight at the latest, so
    # the search starts on the local day of ``moment``. Eight days reach the
    # same weekday again, whatever the time.
    for offset in range(8):
        day = first_day + timedelta(days=offset)
        if day.weekday() not in weekdays:
            continue
        midnight = datetime.combine(day, time())
        start = to_utc(tz, midnight + timedelta(minutes=start_minute))
        end = to_utc(tz, midnight + timedelta(minutes=end_minute))
        if moment < start:
            return start
        if moment < end:
            return moment
    return None


def best_hour(interactions, tz, minimum=3):
    """The local hour at which the recipient interacted most (R63).

    :param interactions: naive UTC datetimes of opens and clicks
    :return: (hour or None, number of counted interactions). Interactions in
      the same local hour of the same day count once; the hour is None with
      fewer than ``minimum`` of them. Ties go to the earliest hour.

    TODO(issue #202, question D2): an open and a click in the same local hour
    of the same day count once, as R63's main sentence says; its aside on
    Mautic could be read as "once per interaction type".
    """
    slots = set()
    for moment in interactions:
        local = to_local(tz, moment)
        slots.add((local.date(), local.hour))
    if len(slots) < minimum:
        return None, len(slots)
    counts = Counter(hour for _day, hour in slots)
    hour = min(counts, key=lambda h: (-counts[h], h))
    return hour, len(slots)


def hour_to_minutes(value):
    """A float hour of the step form (9.25 is 09:15) as whole minutes."""
    return round((value or 0.0) * 60)


def format_minutes(minutes):
    """Minutes after midnight as ``HH:MM`` (24:00 for the end of the day)."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
