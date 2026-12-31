# Copyright 2021 Tecnativa - Jairo Llopis
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import MAXYEAR, MINYEAR, datetime, timedelta
from urllib.parse import quote_plus

from dateutil.parser import isoparse
from dateutil.relativedelta import relativedelta
from pytz import timezone, utc

from odoo.exceptions import ValidationError
from odoo.http import request, route
from odoo.tools import email_normalize

from ...website_sale.controllers import main


class WebsiteSale(main.WebsiteSale):
    def _get_bookings(self):
        """Obtain bookings from current cart."""
        order = request.cart
        order = order.with_context(active_test=False)
        return order.mapped("order_line.resource_booking_ids")

    def _get_indexed_booking(self, index):
        """Get indexed booking from current cart.

        :param int index: 1 is the 1st element.
        """
        bookings = self._get_bookings().sorted("id")
        if not 1 <= index <= len(bookings):
            raise IndexError()
        return bookings[index - 1]

    def _booking_redirection(self, booking, index):
        """Call this method in /schedule and /confirm to redirect if
        the booking has expired.
        """
        if not booking.active:
            msg = request.env._("Booking has expired")
            url = f"/shop/booking/{index}/schedule?error={quote_plus(msg)}"
            booking.sale_order_line_id._sync_resource_bookings()  # re-active
            return request.redirect(url)

    def _booking_refuse(self, index, message):
        """Send the visitor back to the booking's calendar with `message`."""
        return request.redirect(
            f"/shop/booking/{index}/schedule?error={quote_plus(message)}"
        )

    @staticmethod
    def _booking_tz(booking):
        return timezone(booking.type_id.resource_calendar_id.tz or "UTC")

    def _booking_parse_when(self, booking, when):
        """`when` as a naive UTC datetime, or None when it is no date-time.

        A value without an offset is read in the time zone of the booking
        type's calendar, the one the calendar page shows.
        """
        if not isinstance(when, str) or not when.strip():
            return None
        try:
            when_dt = isoparse(when.strip())
            if when_dt.tzinfo is None:
                when_dt = self._booking_tz(booking).localize(when_dt)
            return when_dt.astimezone(utc).replace(tzinfo=None)
        except (ValueError, OverflowError):
            return None

    def _booking_slot_offered(self, booking, start):
        """Whether `start` (naive UTC) is one of the free slots that the
        booking's calendar page offers for that month."""
        tz = self._booking_tz(booking)
        try:
            local = utc.localize(start).astimezone(tz)
            month_start = tz.localize(datetime(local.year, local.month, 1))
            month_end = (
                month_start
                + relativedelta(months=1)
                + timedelta(hours=booking.duration)
            )
        except (ValueError, OverflowError):
            return False
        slots = booking.with_context(tz=tz.zone)._get_available_slots(
            month_start, month_end
        )
        return any(slot == local for day in slots.values() for slot in day)

    @route()
    def shop_checkout(self, try_skip_step=None, **query_params):
        order = request.cart
        order.order_line._sync_resource_bookings()
        if order.order_line.resource_booking_ids.filtered(
            lambda booking: booking.state == "pending"
        ):
            return request.redirect("/shop/booking/1/schedule")
        return super().shop_checkout(
            try_skip_step=try_skip_step,
            **query_params,
        )

    @route(
        [
            "/shop/booking/<int:index>/schedule",
            "/shop/booking/<int:index>/schedule/<int:year>/<int:month>",
        ],
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def booking_schedule(self, index, year=None, month=None, error=None, **post):
        """Schedule pending bookings."""
        if index < 1:
            return request.redirect("/shop/booking/1/schedule")
        # A month the calendar can show, and the months around it
        if (year or month) and not (
            MINYEAR < (year or 0) < MAXYEAR and 1 <= (month or 0) <= 12
        ):
            return request.redirect(f"/shop/booking/{index}/schedule")
        # Proceed to checkout if there are no bookings in this cart
        bookings = self._get_bookings().with_context(checkout_booking_index=index)
        if not bookings:
            return request.redirect("/shop/checkout")
        # Proceed to checkout if we passed the last booking
        try:
            booking = self._get_indexed_booking(index).with_context(
                checkout_booking_index=index
            )
        except IndexError:
            return request.redirect("/shop/checkout")
        redirection = self._booking_redirection(booking, index)
        if redirection:
            return redirection
        count = len(bookings)
        values = booking.with_context(
            tz=booking.type_id.resource_calendar_id.tz
        )._get_calendar_context(year, month)
        values.update(
            {
                "booking_index": index,
                "bookings_count": count,
                "error": error,
                "website_sale_order": request.cart,
                "wizard_title": request.env._(
                    "Pre-schedule your booking (%(index)d of %(total)d)",
                    index=index,
                    total=count,
                ),
            }
        )
        return request.render("website_sale_resource_booking.scheduling", values)

    @route(
        ["/shop/booking/<int:index>/confirm"],
        type="http",
        auth="public",
        website=True,
        sitemap=False,
        methods=["POST"],
    )
    def booking_confirm(
        self, index, partner_name=None, partner_email=None, when=None, **post
    ):
        """Pre-reserve resource booking."""
        if index < 1:
            return request.redirect("/shop/booking/1/schedule")
        try:
            booking_sudo = (
                self._get_indexed_booking(index)
                .sudo()
                .with_context(
                    # Avoid calendar notifications now, SO is still draft
                    dont_notify=True,
                    no_mail_to_attendees=True,
                )
            )
        except IndexError:
            return request.redirect("/shop/checkout")
        redirection = self._booking_redirection(booking_sudo, index)
        if redirection:
            return redirection
        name = partner_name.strip() if isinstance(partner_name, str) else ""
        email = isinstance(partner_email, str) and email_normalize(partner_email)
        start = self._booking_parse_when(booking_sudo, when)
        if not name:
            return self._booking_refuse(
                index, request.env._("Please give the attendee's name.")
            )
        if not email:
            return self._booking_refuse(
                index, request.env._("Please give a valid email for the attendee.")
            )
        if not start or not self._booking_slot_offered(booking_sudo, start):
            return self._booking_refuse(
                index, request.env._("This time is not free. Choose another one.")
            )
        # What setting the start in the booking form did: the stop, duration
        # and resource combination follow from it.
        try:
            with request.env.cr.savepoint():
                booking_sudo.with_context(using_portal=True).write({"start": start})
        except ValidationError as error:
            return self._booking_refuse(index, error.args[0])
        # Store partner info to autocreate and autoconfirm later
        product = booking_sudo.sale_order_line_id.product_id
        booking_sudo.write(
            {
                "expiration": product.resource_booking_expiration,
                "prereserved_email": email,
                "prereserved_name": name,
            }
        )
        return request.redirect(f"/shop/booking/{index + 1}/schedule")
