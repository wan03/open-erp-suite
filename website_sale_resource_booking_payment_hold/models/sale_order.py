# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _booking_hold_released_bookings(self):
        """R109: bookings of this shop order that were released before it
        was paid.

        A line keeps one booking per unit. When it has fewer active bookings
        than units, the missing ones are its cancelled bookings, the most
        recent first. Bookings cancelled because the visitor lowered the
        quantity are not counted.
        """
        self.ensure_one()
        released = self.env["resource.booking"]
        if not self.website_id:
            return released
        for line in self.sudo().order_line.filtered(
            "product_id.resource_booking_type_id"
        ):
            bookings = line.with_context(active_test=False).resource_booking_ids
            active = bookings.filtered("active")
            missing = int(line.product_uom_qty) - len(active)
            if missing > 0:
                released |= (bookings - active).sorted("id", reverse=True)[:missing]
        return released

    def _booking_hold_released_text(self, booking_name):
        return self.env._(
            "The payment arrived, but the booking %(booking)s had already "
            "been released. Reschedule the appointment with the customer or "
            "refund the payment.",
            booking=booking_name,
        )

    def _booking_hold_responsible(self, bookings):
        """R109: the order's salesperson or, without one, an internal user
        responsible for the bookings: their organizer, else a person whose
        calendar was booked. The booking type of `resource_booking` has no
        responsible user of its own (question in the PR)."""
        self.ensure_one()
        # TODO: question 1 on issue #248 (R109, "the booking type's
        # responsible user"): the fallbacks below are this module's default
        # until the maintainer decides.
        candidates = (
            self.user_id
            | bookings.user_id
            | bookings.combination_id.resource_ids.user_id
            | bookings.type_id.combination_rel_ids.combination_id.resource_ids.user_id
        )
        return candidates.filtered(lambda user: user.active and not user.share)[:1]

    def _booking_hold_notify_released(self, bookings):
        """R109: a note in the order's chatter and an activity for the
        responsible person, per released booking. The order stays
        confirmed."""
        self.ensure_one()
        user = self._booking_hold_responsible(bookings)
        lang = user.lang or self.company_id.partner_id.lang or self.env.lang
        order = self.with_context(lang=lang)
        # The attendee may still be the website's archived public partner
        for booking in bookings.with_context(active_test=False):
            text = order._booking_hold_released_text(booking.display_name)
            order.message_post(body=text, subtype_xmlid="mail.mt_note")
            if user:
                order.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=order.env._("Booking released before payment"),
                    note=text,
                    user_id=user.id,
                )
