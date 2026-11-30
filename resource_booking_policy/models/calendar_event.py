# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.fields import Domain

# Context keys set only while the booking policy analyses availability.
IGNORE_MEETINGS_KEY = "resource_booking_policy_ignore_meeting_ids"
PERSONAL_ONLY_KEY = "resource_booking_policy_personal_only"


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    def _search(self, domain, *args, **kwargs):
        """Narrow the events that `resource_booking` counts as busy.

        - R10: the meetings of the other bookings of a session do not make
          the session's resources busy for a booking joining it;
        - R6 rule 3: only events that are not the meeting of a booking.
        """
        ignored = self.env.context.get(IGNORE_MEETINGS_KEY)
        if ignored:
            domain = Domain.AND([domain, [("id", "not in", list(ignored))]])
        if self.env.context.get(PERSONAL_ONLY_KEY):
            domain = Domain.AND([domain, [("resource_booking_ids", "=", False)]])
        return super()._search(domain, *args, **kwargs)

    def write(self, vals):
        """R2, R4, R10: a meeting moved in the calendar moves its booking, which
        must then respect the policy as if the booking had been moved."""
        before = {event: (event.start, event.stop) for event in self}
        result = super().write(vals)
        moved = self.filtered(lambda event: before[event] != (event.start, event.stop))
        bookings = moved.sudo().resource_booking_ids.with_env(self.env)
        if bookings:
            bookings._check_start_policy()
            bookings._check_session_seats()
        return result
