# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _sync_resource_bookings(self):
        """R107: synchronising a cart again never shortens a hold.

        The shop gives every booking of a cart that is synchronised again a
        new hold of the product's timeout from now, for example when the
        quotation is marked as sent after a payment became pending. A
        booking that was held longer keeps its longer hold.
        """
        bookings = self.sudo().with_context(active_test=False).resource_booking_ids
        holds = {
            booking: booking.expiration for booking in bookings.filtered("expiration")
        }
        result = super()._sync_resource_bookings()
        for booking, expiration in holds.items():
            if booking.exists() and booking.active and booking.expiration:
                booking._booking_hold_until(expiration)
        return result
