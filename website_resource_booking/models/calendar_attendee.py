# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# Community emails that our booking emails replace for requesters (R61).
REPLACED_TEMPLATES = (
    "calendar.calendar_template_meeting_invitation",
    "calendar.calendar_template_meeting_changedate",
)


class CalendarAttendee(models.Model):
    _inherit = "calendar.attendee"

    def _booking_email_requesters(self):
        """Attendees who are requesters of a booking whose type sends booking
        emails (R56, R61)."""
        return self.filtered(
            lambda attendee: any(
                booking.type_id.booking_emails
                and attendee.partner_id in booking.partner_ids
                for booking in attendee.event_id.sudo().resource_booking_ids
            )
        )

    def _notify_attendees(self, mail_template, notify_author=False, force_send=False):
        """R61: requesters get our booking emails instead of Community's
        invitation and date-change emails. Other attendees and other emails
        (reminders of the meeting's alarms) are unchanged."""
        replaced = [
            self.env.ref(xmlid, raise_if_not_found=False)
            for xmlid in REPLACED_TEMPLATES
        ]
        attendees = self
        if mail_template and mail_template in replaced:
            attendees = self - self._booking_email_requesters()
        return super(CalendarAttendee, attendees)._notify_attendees(
            mail_template, notify_author=notify_author, force_send=force_send
        )
