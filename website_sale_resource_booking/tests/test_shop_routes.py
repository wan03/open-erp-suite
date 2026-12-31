# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The public `/shop/booking/...` routes (issue #92, items 1 and 5).

The first tests pin what the confirm route did when it set the start through
`odoo.tests.Form`: start, duration, stop and resource combination. The others
check what a visitor can send: only the bookings of their own cart, any value
of `when`, `partner_name`, `partner_email`, `year` and `month` without a
server error, and only free slots.
"""

from calendar import timegm
from datetime import timedelta

from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import QUIET, ShopRouteCase, at

@tagged("post_install", "-at_install")
class TestShopBookingRoutes(ShopRouteCase):
    # What the route did with `Form` (item 1)

    def test_confirm_sets_start_duration_stop_combination(self):
        """A free slot is pre-reserved: start, the type's duration, stop =
        start + duration, the first free combination, a meeting, the
        visitor's data and the expiration; then the next booking."""
        order = self.make_cart(qty=2)
        first, second = order.resource_booking_ids.sorted("id")
        self.visit(order)
        start = at(self.monday, 9)
        response = self.confirm(1, self.iso(start))
        self.assertRedirect(response, "/shop/booking/2/schedule")
        first.invalidate_recordset()
        self.assertEqual(first.start, start)
        self.assertEqual(first.duration, 0.5)
        self.assertEqual(first.stop, start + timedelta(minutes=30))
        self.assertEqual(first.combination_id, self.rbcs[0])
        self.assertEqual(first.state, "scheduled")
        self.assertEqual(first.meeting_id.start, start)
        self.assertEqual(first.meeting_id.stop, start + timedelta(minutes=30))
        self.assertEqual(first.prereserved_name, "Fictional Attendee")
        self.assertEqual(first.prereserved_email, "attendee@example.com")
        self.assertTrue(first.expiration)
        self.assertEqual(second.state, "pending")

    def test_confirm_second_booking_same_time_other_combination(self):
        """The second booking at the same time takes the next free
        combination."""
        order = self.make_cart(qty=2)
        first, second = order.resource_booking_ids.sorted("id")
        self.visit(order)
        start = at(self.monday, 9)
        self.schedule_cart(order, start, start)
        self.assertEqual(first.combination_id, self.rbcs[0])
        self.assertEqual(second.combination_id, self.rbcs[2])

    def test_confirm_time_zone_offset(self):
        """`when` carries its offset; the booking stores it in UTC."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        local = at(self.monday, 11)
        response = self.confirm(1, self.iso(local, "+02:00"))
        self.assertRedirect(response, "/shop/booking/2/schedule")
        self.assertEqual(booking.start, at(self.monday, 9))

    def test_confirm_fixed_combination(self):
        """A product with a fixed combination keeps it."""
        rel = self.rbt.combination_rel_ids.filtered(
            lambda rel: rel.combination_id == self.rbcs[2]
        )
        self.product.resource_booking_type_combination_rel_id = rel
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.assertFalse(booking.combination_auto_assign)
        self.visit(order)
        response = self.confirm(1, self.iso(at(self.monday, 9)))
        self.assertRedirect(response, "/shop/booking/2/schedule")
        self.assertEqual(booking.combination_id, self.rbcs[2])
        self.assertEqual(booking.state, "scheduled")

    def test_schedule_page_lists_free_slots(self):
        """The calendar of the cart's booking offers the free slots."""
        order = self.make_cart(qty=2)
        self.visit(order)
        monday = self.monday
        response = self.get(f"/shop/booking/1/schedule/{monday.year}/{monday.month}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("(1 of 2)", response.text)
        slot = timegm(at(monday, 9).timetuple())
        self.assertIn(f"modal-confirm-{slot}", response.text)
        self.assertIn("/shop/booking/1/confirm", response.text)

    def test_checkout_sends_to_pending_booking(self):
        """The checkout sends a cart with pending bookings to the first one."""
        order = self.make_cart()
        self.visit(order)
        response = self.get("/shop/checkout")
        self.assertRedirect(response, "/shop/booking/1/schedule")

    def test_expired_booking_is_revived(self):
        """An expired booking sends the visitor back to its calendar with a
        message, and comes back pending."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        booking.action_cancel()
        self.visit(order)
        response = self.get("/shop/booking/1/schedule")
        self.assertRedirect(response, "/shop/booking/1/schedule")
        self.assertIn("error=", self.location(response).query)
        booking.invalidate_recordset()
        self.assertTrue(booking.active)
        self.assertEqual(booking.state, "pending")

    # Only the visitor's own cart (item 5)

    def test_no_cart_reaches_no_booking(self):
        """A visitor without a cart reaches nobody's bookings, even with the
        booking's token."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        token = booking._portal_ensure_token()
        self.visit()
        response = self.get(f"/shop/booking/1/schedule?access_token={token}")
        self.assertRedirect(response, "/shop/checkout")
        with mute_logger(*QUIET):
            response = self.confirm(
                1, self.iso(at(self.monday, 9)), access_token=token
            )
        self.assertRedirect(response, "/shop/checkout")
        booking.invalidate_recordset()
        self.assertEqual(booking.state, "pending")

    def test_other_cart_untouched(self):
        """A visitor with their own cart changes only their bookings."""
        other_order = self.make_cart()
        other = other_order.resource_booking_ids
        token = other._portal_ensure_token()
        order = self.make_cart()
        own = order.resource_booking_ids
        self.visit(order)
        response = self.confirm(1, self.iso(at(self.monday, 9)), access_token=token)
        self.assertRedirect(response, "/shop/booking/2/schedule")
        own.invalidate_recordset()
        other.invalidate_recordset()
        self.assertEqual(own.state, "scheduled")
        self.assertEqual(other.state, "pending")
        self.assertFalse(other.prereserved_email)

    def test_index_zero_is_not_last_booking(self):
        """Index 0 is no booking (it used to mean the last one)."""
        order = self.make_cart(qty=2)
        bookings = order.resource_booking_ids
        self.visit(order)
        response = self.get("/shop/booking/0/schedule")
        self.assertRedirect(response, "/shop/booking/1/schedule")
        response = self.confirm(0, self.iso(at(self.monday, 9)))
        self.assertRedirect(response, "/shop/booking/1/schedule")
        bookings.invalidate_recordset()
        self.assertEqual(bookings.mapped("state"), ["pending"] * 2)

    def test_confirm_needs_post(self):
        """A GET (which carries no CSRF token) schedules nothing."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        with mute_logger(*QUIET):
            response = self.get(
                "/shop/booking/1/confirm?"
                f"when={self.iso(at(self.monday, 9)).replace('+', '%2B')}"
                "&partner_name=X&partner_email=x%40example.com"
            )
        self.assertNotEqual(response.status_code, 500)
        booking.invalidate_recordset()
        self.assertEqual(booking.state, "pending")

    # Any value of the parameters (item 5)

    def test_bad_when_refused(self):
        """Malformed or missing `when` sends the visitor back, without a
        server error."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        for when in (
            "not a date",
            "",
            "2027-13-45T99:00:00+00:00",
            "0001-01-01T00:00:00+14:00",
            "9999-12-31T23:59:59-14:00",
            None,
        ):
            with self.subTest(when=when), mute_logger(*QUIET):
                self.assertRefused(self.confirm(1, when), booking)

    def test_bad_partner_values_refused(self):
        """A missing name, or a missing or invalid email, sends the visitor
        back without a server error."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        when = self.iso(at(self.monday, 9))
        for name, email in (
            ("", "attendee@example.com"),
            ("   ", "attendee@example.com"),
            (None, "attendee@example.com"),
            ("Fictional Attendee", ""),
            ("Fictional Attendee", "not an email"),
            ("Fictional Attendee", None),
        ):
            with self.subTest(name=name, email=email), mute_logger(*QUIET):
                response = self.confirm(1, when, name=name, partner_email=email)
                self.assertRefused(response, booking)

    def test_partner_values_cleaned(self):
        """Names are stripped and emails stored normalised."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        response = self.confirm(
            1,
            self.iso(at(self.monday, 9)),
            name="  Fictional Attendee ",
            partner_email=" Attendee@Example.com ",
        )
        self.assertRedirect(response, "/shop/booking/2/schedule")
        self.assertEqual(booking.prereserved_name, "Fictional Attendee")
        self.assertEqual(booking.prereserved_email, "attendee@example.com")

    def test_bad_year_month(self):
        """Out-of-range months and years give no server error."""
        order = self.make_cart()
        self.visit(order)
        for year, month in (
            (2027, 0),
            (2027, 13),
            (0, 1),
            (1, 1),
            (2, 1),
            (9998, 12),
            (9999, 12),
            (99999, 1),
            (10**30, 1),
        ):
            with self.subTest(year=year, month=month), mute_logger(*QUIET):
                response = self.get(f"/shop/booking/1/schedule/{year}/{month}")
                self.assertIn(response.status_code, (200, 303), response.text[:300])

    # Only free slots (item 5)

    def test_busy_slot_refused(self):
        """A time when every combination is taken is refused."""
        order = self.make_cart(qty=3)
        third = order.resource_booking_ids.sorted("id")[2]
        self.visit(order)
        start = at(self.monday, 9)
        self.schedule_cart(order, start, start)
        with mute_logger(*QUIET):
            response = self.confirm(3, self.iso(start))
        self.assertRefused(response, third, index=3)

    def test_closed_time_refused(self):
        """A time outside the type's calendar is refused."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        with mute_logger(*QUIET):
            response = self.confirm(1, self.iso(at(self.monday, 20)))
        self.assertRefused(response, booking)

    def test_past_time_refused(self):
        """A time in the past is never offered, so it is refused."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        with mute_logger(*QUIET):
            response = self.confirm(1, self.iso(at(self.monday - timedelta(14), 9)))
        self.assertRefused(response, booking)

    def test_unoffered_start_refused(self):
        """A start between two offered slots is refused."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        with mute_logger(*QUIET):
            response = self.confirm(1, self.iso(at(self.monday, 9, 10)))
        self.assertRefused(response, booking)

    def test_rescheduling_own_booking(self):
        """A visitor can move their pre-reserved booking to another free
        slot, including next to where it was."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        self.schedule_cart(order, at(self.monday, 9))
        self.schedule_cart(order, at(self.monday, 9, 30))
        self.assertEqual(booking.start, at(self.monday, 9, 30))
        self.assertEqual(booking.state, "scheduled")
