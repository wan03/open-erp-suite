# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    def _booking_hold_until(self, until):
        """Hold these bookings until `until`, or later if they are held
        longer already. Bookings that are not held are left alone."""
        longer = self.sudo().filtered(
            lambda booking: booking.expiration and booking.expiration < until
        )
        if longer:
            longer.with_context(dont_notify=True).write({"expiration": until})
