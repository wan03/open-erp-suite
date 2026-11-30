# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime, time, timedelta

from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResourceBookingType(models.Model):
    _inherit = "resource.booking.type"

    _booking_notice_not_negative = models.Constraint(
        "CHECK (booking_notice >= 0)",
        "The minimum notice cannot be negative.",
    )
    _booking_horizon_days_not_negative = models.Constraint(
        "CHECK (booking_horizon_days >= 0)",
        "The booking horizon cannot be negative.",
    )
    _buffer_before_not_negative = models.Constraint(
        "CHECK (buffer_before >= 0)",
        "The buffer before a booking cannot be negative.",
    )
    _buffer_after_not_negative = models.Constraint(
        "CHECK (buffer_after >= 0)",
        "The buffer after a booking cannot be negative.",
    )
    _seats_per_slot_positive = models.Constraint(
        "CHECK (seats_per_slot >= 1)",
        "A time slot needs at least one seat.",
    )
    _max_seats_per_booking_positive = models.Constraint(
        "CHECK (max_seats_per_booking >= 1)",
        "A booking takes at least one seat.",
    )

    # R1
    booking_notice = fields.Float(
        string="Minimum notice",
        default=24.0,
        help="Hours between now and the earliest time that can be booked. "
        "The modification deadline still decides until when a booking can be "
        "changed or cancelled.",
    )
    # R3
    booking_horizon_days = fields.Integer(
        string="Booking horizon (days)",
        default=0,
        help="How many days ahead a booking may start, counted from today in "
        "the availability calendar's time zone. 0 means no limit.",
    )
    # R5
    buffer_before = fields.Float(
        default=0.0,
        help="Free time kept on the booked resources before each booking.",
    )
    buffer_after = fields.Float(
        default=0.0,
        help="Free time kept on the booked resources after each booking.",
    )
    # R8
    seats_per_slot = fields.Integer(
        default=1,
        help="How many seats one time slot offers. With more than one, several "
        "bookings can share the same time on the same resources.",
    )
    max_seats_per_booking = fields.Integer(
        string="Seats per booking",
        default=1,
        help="The most seats one booking may take, unless a booking manager "
        "makes it.",
    )

    @api.constrains("seats_per_slot", "max_seats_per_booking")
    def _check_max_seats_per_booking(self):
        """R8: a booking never offers more seats than its slot."""
        for booking_type in self:
            if booking_type.max_seats_per_booking > booking_type.seats_per_slot:
                raise ValidationError(
                    self.env._(
                        "%(type)s: seats per booking (%(max)s) cannot be more "
                        "than seats per slot (%(slot)s).",
                        type=booking_type.display_name,
                        max=booking_type.max_seats_per_booking,
                        slot=booking_type.seats_per_slot,
                    )
                )

    def _policy_tz(self):
        self.ensure_one()
        return timezone(self.resource_calendar_id.tz or "UTC")

    def _policy_earliest_start(self):
        """R1: naive UTC time from which a booking may start."""
        self.ensure_one()
        return fields.Datetime.now() + timedelta(hours=self.booking_notice)

    def _policy_horizon_end(self):
        """R3: naive UTC time before which a booking must start, or None.

        The last allowed date is today plus the horizon, both in the type time
        zone.
        """
        self.ensure_one()
        if not self.booking_horizon_days:
            return None
        tz = self._policy_tz()
        today = utc.localize(fields.Datetime.now()).astimezone(tz).date()
        first_refused = today + timedelta(days=self.booking_horizon_days + 1)
        return (
            tz.localize(datetime.combine(first_refused, time()))
            .astimezone(utc)
            .replace(tzinfo=None)
        )

    def _policy_start_allowed(self, start):
        """R1-R4: whether a naive UTC start respects notice and horizon."""
        self.ensure_one()
        horizon_end = self._policy_horizon_end()
        return start >= self._policy_earliest_start() and (
            horizon_end is None or start < horizon_end
        )

    @api.model
    def _policy_max_buffers(self):
        """Largest buffers of any type, in hours (to widen searches)."""
        self.flush_model(["buffer_before", "buffer_after"])
        self.env.cr.execute(
            "SELECT COALESCE(MAX(buffer_before), 0), COALESCE(MAX(buffer_after), 0)"
            " FROM resource_booking_type"
        )
        return self.env.cr.fetchone()
