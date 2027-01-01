# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R106-R108 through the shop's booking pages: while a customer's payment is
pending, another customer cannot take the slot; once the payment is
abandoned and the hold ends, the slot is free again."""

from datetime import timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.website_sale_resource_booking.tests.common import (
    QUIET,
    ShopRouteCase,
    at,
)


@tagged("post_install", "-at_install")
class TestShopSlot(ShopRouteCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # One resource combination only: a second booking at the same time
        # would need the same resources.
        cls.rbt.combination_rel_ids[1:].unlink()
        pm_unknown = cls.env.ref("payment.payment_method_unknown")
        cls.provider = cls.env["payment.provider"].create(
            {
                "name": "Fictional slow provider",
                "code": "none",
                "state": "test",
                "payment_method_ids": [Command.set(pm_unknown.ids)],
                "booking_hold_hours": 24,
            }
        )
        pm_unknown.active = True
        cls.pm_unknown = pm_unknown

    def scheduled_cart(self, name, start):
        """A visitor's new cart, whose booking they ask for at `start`."""
        order = self.make_cart()
        self.visit(order)
        return order, self.confirm(1, self.iso(start), name=name)

    def pay_pending(self, order):
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": self.provider.id,
                "payment_method_id": self.pm_unknown.id,
                "amount": order.amount_total,
                "currency_id": order.currency_id.id,
                "partner_id": order.partner_id.id,
                "operation": "online_redirect",
                "sale_order_ids": [Command.set(order.ids)],
            }
        )
        tx._set_pending()
        return tx

    @mute_logger(*QUIET)
    def test_slot_held_then_freed(self):
        """R106, R107: A's payment is pending, so two hours later (when the
        shop's one-hour hold would have ended) the cron keeps A's booking
        and B is sent back to the calendar. R108: A abandons the payment;
        when A's hold ends the cron frees the slot, and C books it."""
        start = at(self.monday, 9)
        a_order, response = self.scheduled_cart("Fictional Shopper A", start)
        self.assertRedirect(response, "/shop/booking/2/schedule")
        a_booking = a_order.resource_booking_ids
        self.assertEqual(a_booking.start, start)
        tx = self.pay_pending(a_order)
        hold_end = a_booking.expiration
        self.assertGreater(hold_end, fields.Datetime.now() + timedelta(hours=23))
        with freeze_time(fields.Datetime.now() + timedelta(hours=2)):
            self.env["resource.booking"]._cron_cancel_expired()
        self.assertEqual(a_booking.state, "scheduled")
        b_order, response = self.scheduled_cart("Fictional Shopper B", start)
        self.assertRefused(response, b_order.resource_booking_ids)
        tx._set_canceled()
        self.assertEqual(a_booking.expiration, hold_end)
        with freeze_time(hold_end):
            self.env["resource.booking"]._cron_cancel_expired()
        self.assertEqual(a_booking.state, "scheduled")
        with freeze_time(hold_end + timedelta(seconds=1)):
            self.env["resource.booking"]._cron_cancel_expired()
        self.assertEqual(a_booking.state, "canceled")
        c_order, response = self.scheduled_cart("Fictional Shopper C", start)
        self.assertRedirect(response, "/shop/booking/2/schedule")
        c_booking = c_order.resource_booking_ids
        self.assertEqual(c_booking.start, start)
        self.assertEqual(c_booking.state, "scheduled")
