# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    def write(self, vals):
        """R59: a meeting moved from the calendar moves its booking, and the
        requesters are told as for any other change."""
        result = super().write(vals)
        if {"start", "stop", "duration", "allday"} & set(vals):
            self.sudo().resource_booking_ids.with_env(self.env)._booking_emails_sync()
        return result

    def unlink(self):
        """R60: a booking whose meeting is deleted other than by
        unscheduling it is announced as cancelled."""
        bookings = self.sudo().resource_booking_ids
        result = super().unlink()
        bookings.exists()._booking_emails_sync()
        return result
