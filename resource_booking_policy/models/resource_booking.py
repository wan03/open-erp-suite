# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime, time, timedelta

from pytz import utc

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.resource_booking.models.resource_booking import (
    _availability_is_fitting,
    _merge_intervals,
)

from .calendar_event import IGNORE_MEETINGS_KEY, PERSONAL_ONLY_KEY

# R14: values that decide when a booking takes which resources.
SLOT_FIELDS = (
    "start",
    "stop",
    "duration",
    "combination_id",
    "combination_auto_assign",
    "seat_count",
    "active",
    "type_id",
)
# Of those, the ones that start a lock when a booking is created.
CREATE_LOCK_FIELDS = ("start", "stop", "combination_id", "seat_count")
# Set while this module creates or writes bookings: the combination is then
# assigned for that operation, not recomputed later by a flush.
ASSIGNING_KEY = "resource_booking_policy_assigning"


def _aware(value):
    """Naive UTC datetime -> aware UTC datetime."""
    return utc.localize(value)


def _naive(value):
    """Aware datetime -> naive UTC datetime."""
    return value.astimezone(utc).replace(tzinfo=None)


def _overlap(start1, stop1, start2, stop2):
    """Half-open intervals overlap (R6)."""
    return start1 < stop2 and start2 < stop1


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    _seat_count_positive = models.Constraint(
        "CHECK (seat_count >= 1)",
        "A booking takes at least one seat.",
    )

    # R9
    seat_count = fields.Integer(
        string="Seats",
        default=1,
        tracking=True,
        help="Seats this booking takes in its time slot.",
    )

    # Context and helpers

    def _policy_is_manager(self):
        """Manager context: a booking manager outside the portal (R2)."""
        return not self.env.context.get("using_portal") and self.env.user.has_group(
            "resource_booking.group_manager"
        )

    def _policy_snapshot(self):
        return {
            booking: tuple(booking[name] for name in SLOT_FIELDS) for booking in self
        }

    def _policy_same_session(self, other, combination, start, stop):
        """R10: whether `other` belongs to this booking's session when this
        booking takes `combination` at [start, stop)."""
        return (
            self.type_id.seats_per_slot > 1
            and other.type_id == self.type_id
            and other.combination_id == combination
            and other.start == start
            and other.stop == stop
        )

    def _policy_padded(self, start, stop):
        """R5: padded interval of this booking at [start, stop)."""
        return (
            start - timedelta(hours=self.type_id.buffer_before),
            stop + timedelta(hours=self.type_id.buffer_after),
        )

    def _policy_occupancy(self, resources, start, stop):
        """What occupies `resources` around [start, stop) (naive UTC).

        Returns ``(bookings, events)``:

        - the other active bookings with a meeting that use any of the
          resources and whose padded interval may reach the window (R6 rule 2);
        - for each person resource id, the naive UTC intervals of the events
          that `resource_booking` counts as busy for it and that are not the
          meeting of a booking (R6 rule 3).
        """
        max_before, max_after = self.env["resource.booking.type"]._policy_max_buffers()
        bookings = (
            self.env["resource.booking"]
            .sudo()
            .search(
                [
                    ("id", "not in", self._origin.ids),
                    ("meeting_id", "!=", False),
                    ("combination_id.resource_ids", "in", resources.ids),
                    ("start", "<", stop + timedelta(hours=max_before)),
                    ("stop", ">", start - timedelta(hours=max_after)),
                ]
            )
        )
        tz = self.type_id._policy_tz()
        calendar = (
            self.env["resource.calendar"]
            .sudo()
            .with_context(**{PERSONAL_ONLY_KEY: True})
        )
        events = {}
        for resource in resources.filtered(lambda res: res.resource_type == "user"):
            busy = calendar._calendar_event_busy_intervals(
                _aware(start).astimezone(tz), _aware(stop).astimezone(tz), resource, -1
            )
            events[resource.id] = [
                (_naive(event_start), _naive(event_stop))
                for event_start, event_stop, _leaves in busy
            ]
        return bookings, events

    def _policy_occupancy_for(self, combinations, start, stop):
        padded_start, padded_stop = self._policy_padded(start, stop)
        return self._policy_occupancy(
            combinations.resource_ids, padded_start, padded_stop
        )

    def _policy_buffer_conflict(self, occupancy, combination, start, stop):
        """R6 rules 2 and 3 for this booking on `combination` at [start, stop)."""
        bookings, events = occupancy
        padded_start, padded_stop = self._policy_padded(start, stop)
        resources = combination.resource_ids
        for other in bookings:
            if not other.combination_id.resource_ids & resources:
                continue
            if self._policy_same_session(other, combination, start, stop):
                continue
            other_start, other_stop = other._policy_padded(other.start, other.stop)
            if _overlap(padded_start, padded_stop, other_start, other_stop):
                return True
        return any(
            _overlap(padded_start, padded_stop, event_start, event_stop)
            for resource in resources
            for event_start, event_stop in events.get(resource.id, ())
        )

    def _policy_session_of(self, occupancy, combination, start, stop):
        bookings = occupancy[0]
        return bookings.filtered(
            lambda other: self._policy_same_session(other, combination, start, stop)
        )

    def _policy_seats_left(self, occupancy, combination, start, stop):
        """R11: seats left on `combination` at [start, stop) for this booking."""
        session = self._policy_session_of(occupancy, combination, start, stop)
        return self.type_id.seats_per_slot - sum(session.mapped("seat_count"))

    def _policy_calendar_fit(self, combination, start, stop, ignored_meetings):
        """R6 rule 1: `resource_booking`'s own availability rules, with the
        meetings of the session ignored (R10)."""
        start_dt = fields.Datetime.context_timestamp(self, start)
        stop_dt = fields.Datetime.context_timestamp(self, stop)
        booking = self.with_context(**{IGNORE_MEETINGS_KEY: list(ignored_meetings)})
        intervals = booking._get_intervals(
            start_dt, stop_dt, combination.with_env(booking.env)
        )
        return _availability_is_fitting(intervals, start_dt, stop_dt)

    def _policy_fits(self, combination, start, stop, occupancy):
        """R6, R10: whether this booking fits on `combination` at [start, stop)."""
        session = self._policy_session_of(occupancy, combination, start, stop)
        if self.type_id.seats_per_slot > 1:
            taken = sum(session.mapped("seat_count"))
            if taken + max(self.seat_count, 1) > self.type_id.seats_per_slot:
                return False
        return self._policy_calendar_fit(
            combination, start, stop, session.meeting_id.ids
        ) and not self._policy_buffer_conflict(occupancy, combination, start, stop)

    def _policy_combinations(self):
        """Combinations that slots are listed for: the one chosen, or all of
        the type's when assigned automatically."""
        if self.combination_id and not self.combination_auto_assign:
            return self.combination_id
        return self.type_id.combination_rel_ids.combination_id

    # Slot listing (R1, R3, R6, R10, R11, R16)

    def _get_available_slot_seats(self, start_dt, end_dt):
        """Offered starts between two tz-aware datetimes, with seats left.

        :return: dict of tz-aware start (in the zone of ``start_dt``) to the
            number of seats left (1 for types without seats).
        """
        self.ensure_one()
        btype = self.type_id
        result = {}
        combinations = self._policy_combinations()
        if not combinations:
            return result
        duration = timedelta(hours=self.duration)
        step = timedelta(hours=btype.slot_duration) or duration
        earliest = max(start_dt, _aware(btype._policy_earliest_start()))
        horizon_end = btype._policy_horizon_end()
        if horizon_end:
            end_dt = min(end_dt, _aware(horizon_end) + duration)
        if earliest >= end_dt or not duration:
            return result
        # As in `resource_booking`, the grid starts at the first free time of
        # each day.
        tz = btype._policy_tz()
        day_start = tz.localize(
            datetime.combine(earliest.astimezone(tz).date(), time())
        )
        occupancy = self._policy_occupancy_for(
            combinations, _naive(day_start), _naive(end_dt)
        )
        for combination in combinations:
            for start in self._policy_grid(
                occupancy, combination, day_start, end_dt, duration, step
            ):
                if start < earliest or (horizon_end and _naive(start) >= horizon_end):
                    continue
                seats = self._policy_slot_seats(
                    occupancy, combination, _naive(start), _naive(start + duration)
                )
                if seats > 0:
                    key = start.astimezone(start_dt.tzinfo)
                    result[key] = max(result.get(key, 0), seats)
        return result

    def _policy_grid(self, occupancy, combination, day_start, end_dt, duration, step):
        """Starts on `resource_booking`'s grid for one combination: from the
        start of each free interval, every slot step, while the booking fits.

        With seats, the meetings of this type on this combination do not
        break the free intervals: sessions are found on the grid, and their
        overlaps are refused by the buffer rule (R6 rule 2).
        """
        ignored = []
        if self.type_id.seats_per_slot > 1:
            ignored = (
                occupancy[0]
                .filtered(
                    lambda other: other.type_id == self.type_id
                    and other.combination_id == combination
                )
                .meeting_id.ids
            )
        booking = self.with_context(**{IGNORE_MEETINGS_KEY: ignored})
        intervals = _merge_intervals(
            booking._get_intervals(day_start, end_dt, combination.with_env(booking.env))
        )
        for free_start, free_stop, _records in intervals:
            start = free_start
            while start + duration <= free_stop:
                yield start
                start += step

    def _policy_slot_seats(self, occupancy, combination, start, stop):
        """Seats left at [start, stop) on `combination`; 0 when it does not
        fit (R6, R10, R11). Naive UTC times."""
        if self._policy_buffer_conflict(occupancy, combination, start, stop):
            return 0
        if self.type_id.seats_per_slot <= 1:
            return 1
        return self._policy_seats_left(occupancy, combination, start, stop)

    def _get_available_slots(self, start_dt, end_dt):
        """R1, R3, R6, R10, R11: replaces `resource_booking`'s listing, which
        uses the change deadline as notice and knows no buffers or seats."""
        result = {}
        for start in sorted(self._get_available_slot_seats(start_dt, end_dt)):
            result.setdefault(start.date(), []).append(start)
        return result

    # Assignment (R6, R12)

    def _get_best_combination(self):
        """R12: fill open sessions first; R6: skip combinations whose buffers
        conflict."""
        if not (self.start and self.stop and self.type_id):
            return super()._get_best_combination()
        if self._policy_holds_slot():
            # Recomputed while its meeting is synced: the booking keeps the
            # slot it holds, even if the policy changed since (R13).
            return self.combination_id
        priorized = self.type_id._get_combinations_priorized()
        candidates = self.combination_id + (priorized - self.combination_id)
        occupancy = self._policy_occupancy_for(candidates, self.start, self.stop)
        if self.type_id.seats_per_slot > 1:
            with_session = priorized.filtered(
                lambda combination: self._policy_session_of(
                    occupancy, combination, self.start, self.stop
                )
            )
            candidates = with_session + (candidates - with_session)
        for combination in candidates:
            if self._policy_fits(combination, self.start, self.stop, occupancy):
                return combination
        best = super()._get_best_combination()
        if not best and self._origin and self.env.context.get(ASSIGNING_KEY):
            self._policy_raise_no_combination(candidates, occupancy)
        return best

    def _policy_holds_slot(self):
        """Whether this booking's meeting already holds its current slot on
        its current combination."""
        meeting = self.meeting_id
        return bool(
            self.combination_id
            and self.combination_id in self.type_id.combination_rel_ids.combination_id
            and meeting
            and (meeting.start, meeting.stop) == (self.start, self.stop)
        )

    def _policy_raise_no_combination(self, candidates, occupancy):
        """R6, R10: refuse a saved booking that no combination can take, rather
        than leave it scheduled without resources.

        Only while this module creates or writes the booking: `resource_booking`'s
        portal route catches a refused start but keeps the pending recompute,
        which then runs again at the end of the request, where it must stay
        silent as it does without this module."""
        sessions_left = [
            self._policy_seats_left(occupancy, combination, self.start, self.stop)
            for combination in candidates
            if self.type_id.seats_per_slot > 1
            and self._policy_session_of(occupancy, combination, self.start, self.stop)
        ]
        if sessions_left:
            raise ValidationError(
                self.env._(
                    "%(booking)s needs %(wanted)s seats, but only %(left)s "
                    "seats are left at this time.",
                    booking=self.display_name,
                    wanted=self.seat_count,
                    left=max(max(sessions_left), 0),
                )
            )
        raise ValidationError(
            self.env._(
                "Cannot schedule %(booking)s: no resource combination of its type "
                "is free at that time.",
                booking=self.display_name,
            )
        )

    # Checks

    @api.constrains("combination_id", "meeting_id", "type_id")
    def _check_scheduling(self):
        """R6, R10: `resource_booking`'s check, with the session's meetings
        ignored, then the buffers."""
        seated = self.filtered(
            lambda booking: booking.type_id.seats_per_slot > 1
            and booking.meeting_id
            and booking.start
            and booking.combination_id
        )
        result = super(ResourceBooking, self - seated)._check_scheduling()
        for booking in seated:
            session = booking._policy_session()
            super(
                ResourceBooking,
                booking.with_context(**{IGNORE_MEETINGS_KEY: session.meeting_id.ids}),
            )._check_scheduling()
        self._check_buffers()
        return result

    def _policy_session(self):
        """R10: the other bookings of this booking's session."""
        self.ensure_one()
        if self.type_id.seats_per_slot <= 1 or not self.meeting_id:
            return self.browse()
        return (
            self.sudo()
            .search(
                [
                    ("id", "!=", self.id),
                    ("meeting_id", "!=", False),
                    ("type_id", "=", self.type_id.id),
                    ("combination_id", "=", self.combination_id.id),
                    ("start", "=", self.start),
                    ("stop", "=", self.stop),
                ]
            )
            .with_env(self.env)
        )

    def _check_buffers(self):
        """R6 rules 2 and 3 for scheduled bookings that did not happen yet."""
        now = fields.Datetime.now()
        unfitting = self.browse()
        for booking in self.filtered(
            lambda one: one.active and one.meeting_id and one.start and one.stop
        ):
            if booking.stop < now:
                continue
            occupancy = booking._policy_occupancy_for(
                booking.combination_id, booking.start, booking.stop
            )
            if booking._policy_buffer_conflict(
                occupancy, booking.combination_id, booking.start, booking.stop
            ):
                unfitting |= booking
        if unfitting:
            raise ValidationError(
                self.env._(
                    "Cannot schedule these bookings because the time kept free "
                    "before or after them overlaps another booking or a busy "
                    "event of their resources:\n\n- %s",
                    "\n- ".join(unfitting.mapped("display_name")),
                )
            )

    def _check_session_seats(self):
        """R10: a session never holds more seats than its slot.

        Called when a booking joins a session or grows (create, or a change of
        time, resources, type, seats or state), never for other changes, so
        that lowering the seats of a type keeps existing bookings valid (R13).
        """
        for booking in self.filtered(
            lambda one: one.active
            and one.meeting_id
            and one.start
            and one.type_id.seats_per_slot > 1
        ):
            taken = sum(booking._policy_session().mapped("seat_count"))
            seats = booking.type_id.seats_per_slot
            if taken + booking.seat_count > seats:
                raise ValidationError(
                    self.env._(
                        "%(booking)s needs %(wanted)s seats, but only %(left)s "
                        "seats are left at this time.",
                        booking=booking.display_name,
                        wanted=booking.seat_count,
                        left=max(seats - taken, 0),
                    )
                )

    @api.constrains("seat_count", "type_id")
    def _check_seat_count(self):
        """R9: seats of a booking within the type's limits."""
        is_manager = self._policy_is_manager()
        for booking in self:
            btype = booking.type_id
            if booking.seat_count > btype.seats_per_slot:
                raise ValidationError(
                    self.env._(
                        "%(booking)s takes %(seats)s seats, but a time slot of "
                        "%(type)s has only %(slot)s.",
                        booking=booking.display_name,
                        seats=booking.seat_count,
                        type=btype.display_name,
                        slot=btype.seats_per_slot,
                    )
                )
            if not is_manager and booking.seat_count > btype.max_seats_per_booking:
                raise ValidationError(
                    self.env._(
                        "%(booking)s takes %(seats)s seats, but one booking of "
                        "%(type)s may take at most %(max)s.",
                        booking=booking.display_name,
                        seats=booking.seat_count,
                        type=btype.display_name,
                        max=btype.max_seats_per_booking,
                    )
                )

    def _check_start_policy(self):
        """R2, R4: outside manager context, a start must respect the type's
        minimum notice and horizon."""
        if self._policy_is_manager():
            return
        refused = self.filtered(
            lambda booking: booking.start
            and not booking.type_id._policy_start_allowed(booking.start)
        )
        if refused:
            raise ValidationError(
                self.env._(
                    "These bookings start too soon or too far ahead for their "
                    "type:\n\n- %s",
                    "\n- ".join(refused.mapped("display_name")),
                )
            )

    # Locking (R14) and writes

    @api.model
    def _policy_resources_to_lock(self, btype, combination, auto_assign):
        """R14: resources a booking of `btype` may use: those of its chosen
        combination, or of all the type's combinations when assigned
        automatically."""
        if auto_assign or not combination:
            combination |= btype.sudo().combination_rel_ids.combination_id
        return combination.sudo().resource_ids

    def _policy_lock_resources(self, vals):
        """R14: lock the resources these bookings may use after `vals`."""
        Type = self.env["resource.booking.type"]
        Combination = self.env["resource.booking.combination"]
        resources = self.env["resource.resource"]
        for booking in self:
            btype = Type.browse(vals.get("type_id", booking.type_id.id))
            combination = Combination.browse(
                vals.get("combination_id", booking.combination_id.id)
            )
            auto_assign = vals.get(
                "combination_auto_assign", booking.combination_auto_assign
            )
            resources |= self._policy_resources_to_lock(btype, combination, auto_assign)
        resources._booking_lock()

    @api.model_create_multi
    def create(self, vals_list):
        Type = self.env["resource.booking.type"]
        Combination = self.env["resource.booking.combination"]
        defaults = self.default_get(["type_id", "combination_auto_assign"])
        resources = self.env["resource.resource"]
        for vals in vals_list:
            if not any(vals.get(name) for name in CREATE_LOCK_FIELDS):
                continue
            vals = {**defaults, **vals}
            resources |= self._policy_resources_to_lock(
                Type.browse(vals.get("type_id")),
                Combination.browse(vals.get("combination_id")),
                vals.get("combination_auto_assign", True),
            )
        resources._booking_lock()
        bookings = (
            super(ResourceBooking, self.with_context(**{ASSIGNING_KEY: True}))
            .create(vals_list)
            .with_env(self.env)
        )
        bookings._check_start_policy()
        bookings._check_session_seats()
        return bookings

    def write(self, vals):
        booking_self = self.with_context(**{ASSIGNING_KEY: True})
        if not any(name in vals for name in SLOT_FIELDS):
            return super(ResourceBooking, booking_self).write(vals)
        self._policy_lock_resources(vals)
        before = self._policy_snapshot()
        result = super(ResourceBooking, booking_self).write(vals)
        after = self._policy_snapshot()
        if "start" in vals:
            self.filtered(
                lambda booking: booking.start != before[booking][0]
            )._check_start_policy()
        self.filtered(
            lambda booking: before[booking] != after[booking]
        )._check_session_seats()
        return result
