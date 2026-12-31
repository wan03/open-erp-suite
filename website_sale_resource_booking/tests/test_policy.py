# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shop bookings follow `resource_booking_policy` (issue #92, item 6).

This module does not depend on `resource_booking_policy`. These tests run
only when it is installed too (CI installs every module of the repository
together) and are skipped otherwise.
"""

from calendar import timegm
from unittest import SkipTest

from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import QUIET, ShopRouteCase, at, next_monday


@tagged("post_install", "-at_install")
class TestShopBookingPolicy(ShopRouteCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "booking_notice" not in cls.env["resource.booking.type"]._fields:
            raise SkipTest("resource_booking_policy is not installed")
        # One fixed combination, so that buffers and seats act on the same
        # resources.
        rel = cls.rbt.combination_rel_ids.filtered(
            lambda rel: rel.combination_id == cls.rbcs[0]
        )
        cls.product.resource_booking_type_combination_rel_id = rel

    def slot_offered(self, start, index=1):
        """Whether the calendar of the cart's booking `index` offers
        `start`."""
        response = self.get(
            f"/shop/booking/{index}/schedule/{start.year}/{start.month}"
        )
        self.assertEqual(response.status_code, 200)
        return f"modal-confirm-{timegm(start.timetuple())}" in response.text

    def test_notice(self):
        """A start sooner than the type's minimum notice is neither offered
        nor accepted."""
        self.rbt.booking_notice = 24 * 30
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        start = at(self.monday, 9)
        self.assertFalse(self.slot_offered(start))
        with mute_logger(*QUIET):
            self.assertRefused(self.confirm(1, self.iso(start)), booking)
        far = at(next_monday(6), 9)
        self.assertTrue(self.slot_offered(far))
        self.schedule_cart(order, far)

    def test_horizon(self):
        """A start beyond the type's horizon is neither offered nor
        accepted."""
        self.rbt.booking_horizon_days = 3
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.visit(order)
        start = at(self.monday, 9)
        self.assertFalse(self.slot_offered(start))
        with mute_logger(*QUIET):
            self.assertRefused(self.confirm(1, self.iso(start)), booking)

    def test_buffers(self):
        """The time kept free after a booking cannot be booked."""
        self.rbt.buffer_after = 1
        order = self.make_cart(qty=2)
        second = order.resource_booking_ids.sorted("id")[1]
        self.visit(order)
        self.schedule_cart(order, at(self.monday, 9))
        self.assertFalse(self.slot_offered(at(self.monday, 9, 30), index=2))
        self.assertTrue(self.slot_offered(at(self.monday, 10, 30), index=2))
        with mute_logger(*QUIET):
            response = self.confirm(2, self.iso(at(self.monday, 9, 30)))
        self.assertRefused(response, second, index=2)
        response = self.confirm(2, self.iso(at(self.monday, 10, 30)))
        self.assertRedirect(response, "/shop/booking/3/schedule")
        self.assertEqual(second.state, "scheduled")

    def test_seats(self):
        """Bookings share a slot up to its seats; then it is refused."""
        self.rbt.seats_per_slot = 2
        order = self.make_cart(qty=3)
        first, second, third = order.resource_booking_ids.sorted("id")
        self.visit(order)
        start = at(self.monday, 9)
        self.schedule_cart(order, start)
        self.assertTrue(self.slot_offered(start, index=2))
        self.schedule_cart(order, start, start)
        self.assertFalse(self.slot_offered(start, index=3))
        self.assertEqual(first.meeting_id.start, start)
        self.assertEqual(second.meeting_id.start, start)
        self.assertEqual(first.combination_id, second.combination_id)
        with mute_logger(*QUIET):
            response = self.confirm(3, self.iso(start))
        self.assertRefused(response, third, index=3)
