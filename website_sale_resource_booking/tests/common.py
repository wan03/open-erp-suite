# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data for the tests of issue #92 (survey item P14, feature W4).

All data is fictional. Bookings are made on a Monday one to two weeks ahead,
so that the minimum notice of `resource_booking` (24 hours) and of
`resource_booking_policy` (24 hours by default), when installed, never refuse
them.
"""

from datetime import date, datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit

from odoo import Command, http
from odoo.tests import HttpCase

from odoo.addons.resource_booking.tests.common import create_test_data

# Loggers of refused requests, kept quiet in the tests that send them.
QUIET = ("odoo.http", "odoo.addons.website.models.ir_http", "werkzeug")


def next_monday(weeks_ahead=1):
    """A Monday `weeks_ahead` weeks or a few days more from today."""
    today = date.today()
    return today + timedelta(days=(7 - today.weekday()) % 7 + 7 * weeks_ahead)


def at(day, hour, minute=0):
    """Naive UTC datetime (the test calendars are in UTC)."""
    return datetime.combine(day, time(hour, minute))


class ShopBookingMixin:
    """Booking type, products and carts for the shop tests."""

    @classmethod
    def setup_shop_data(cls):
        create_test_data(cls)
        cls.env = cls.env(context=dict(cls.env.context, mail_notify_force_send=False))
        # Combinations are tried in their sequence: on a Monday, the first is
        # the "Mon" one, then "MonTue" (the others are not available).
        cls.rbt.write(
            {
                "combination_assignment": "sorted",
                "requester_advice": "Bring the fictional voucher.",
            }
        )
        cls.website = cls.env["website"].get_current_website()
        cls.product = cls.env["product.product"].create(
            {
                "list_price": 100,
                "name": "Fictional bookable service",
                "resource_booking_type_id": cls.rbt.id,
                "website_published": True,
            }
        )
        cls.monday = next_monday()

    @classmethod
    def make_cart(cls, partner=None, qty=1, product=None, user=None):
        """A draft eCommerce order, as the shop makes it for a visitor, or as
        the user `user` makes it when given."""
        partner = partner or cls.website.user_id.partner_id
        Order = cls.env["sale.order"]
        if user:
            Order = Order.with_user(user)
        return Order.with_context(website_id=cls.website.id).create(
            {
                "website_id": cls.website.id,
                "partner_id": partner.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": (product or cls.product).id,
                            "product_uom_qty": qty,
                        }
                    )
                ],
            }
        )


class ShopRouteCase(ShopBookingMixin, HttpCase):
    """Visitors of the shop, with their cart in their session."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_shop_data()

    # Helpers

    def visit(self, order=None):
        """Start a visitor session whose cart is `order`."""
        session = self.authenticate(None, None)
        if order:
            session["sale_order_id"] = order.id
        http.root.session_store.save(session)

    def confirm(self, index, when, name="Fictional Attendee", **extra):
        data = {
            "csrf_token": http.Request.csrf_token(self),
            "when": when,
            "partner_name": name,
            "partner_email": "attendee@example.com",
        }
        data.update(extra)
        data = {key: value for key, value in data.items() if value is not None}
        return self.url_open(
            f"/shop/booking/{index}/confirm", data=data, allow_redirects=False
        )

    def get(self, url):
        return self.url_open(url, allow_redirects=False)

    def location(self, response):
        return urlsplit(response.headers.get("Location", ""))

    def assertRedirect(self, response, path):
        self.assertIn(response.status_code, (301, 302, 303), response.text[:500])
        self.assertEqual(self.location(response).path, path)

    def assertRefused(self, response, booking, index=1):
        """Sent back to the booking's calendar with an error, and the
        booking is not scheduled."""
        self.assertRedirect(response, f"/shop/booking/{index}/schedule")
        self.assertTrue(parse_qs(self.location(response).query).get("error"))
        booking.invalidate_recordset()
        self.assertEqual(booking.state, "pending")
        self.assertFalse(booking.start)
        self.assertFalse(booking.meeting_id)
        self.assertFalse(booking.prereserved_email)

    def iso(self, naive_utc, offset="+00:00"):
        return naive_utc.isoformat() + offset

    def schedule_cart(self, order, *starts):
        """Schedule the cart's bookings in order, through the route."""
        for index, start in enumerate(starts, 1):
            response = self.confirm(index, self.iso(start))
            self.assertRedirect(response, f"/shop/booking/{index + 1}/schedule")
