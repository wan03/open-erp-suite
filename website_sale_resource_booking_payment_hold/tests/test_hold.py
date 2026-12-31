# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R106-R108: holds of shop bookings while their payment is confirmed
(acceptance tests 87-89), and the slot they keep from other customers."""

from datetime import timedelta

from freezegun import freeze_time
from pytz import utc

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import SLOT, HoldCommon, at


@tagged("post_install", "-at_install")
class TestHold(HoldCommon):
    def setUp(self):
        super().setUp()
        # W1: held at 11:30, so its hold ends at 12:30
        self.order, self.booking = self.make_held_cart(self.customer_a, at(11, 30))
        self.assertEqual(self.booking.expiration, at(12, 30))

    def test_87_fresh_hold_when_payment_starts(self):
        """Test 87 (R106): a transaction for W1 created at 12:00 holds the
        booking until 13:00 (now + the product's booking timeout)."""
        self.make_transaction(self.order, at(12))
        self.assertEqual(self.booking.expiration, at(13))

    def test_r106_never_shortens(self):
        """R106: the later of the current hold and the fresh one: a second
        payment started at 12:05 extends to 13:05, a third one at 12:01
        leaves 13:05."""
        self.make_transaction(self.order, at(12, 5))
        self.assertEqual(self.booking.expiration, at(13, 5))
        self.make_transaction(self.order, at(12, 1))
        self.assertEqual(self.booking.expiration, at(13, 5))

    def test_r106_only_held_bookings_of_shop_orders(self):
        """R106: a held booking of a shop order is held again; a booking that
        is no longer held (no expiration) does not get a hold, and an order
        without a website is left alone."""
        other_order, other_booking = self.make_held_cart(
            self.customer_b, at(11, 30), start=SLOT + timedelta(hours=1)
        )
        other_booking.expiration = False
        self.make_transaction(self.order, at(12))
        self.make_transaction(other_order, at(12))
        self.assertEqual(self.booking.expiration, at(13))
        self.assertFalse(other_booking.expiration)
        self.booking.expiration = at(12, 30)
        self.order.website_id = False
        self.make_transaction(self.order, at(12, 10))
        self.assertEqual(self.booking.expiration, at(12, 30))

    def test_88_longer_hold_while_pending(self):
        """Test 88 (R107): with D1 holding 24 hours, the transaction becomes
        pending at 12:10, so the booking is held until 2026-12-02 12:10."""
        self.provider.booking_hold_hours = 24
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        self.assertEqual(tx.state, "pending")
        self.assertEqual(self.booking.expiration, at(12, 10, days=1))

    def test_r107_no_setting_no_longer_hold(self):
        """R107: with 0 hours, a pending payment keeps the hold of R106."""
        self.provider.booking_hold_hours = 0
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        self.assertEqual(self.booking.expiration, at(13))

    def test_r107_hold_survives_post_processing(self):
        """R107: what follows a pending payment does not shorten the hold:
        the quotation is marked as sent (as Community's post-processing of
        a pending payment does) and the cart's bookings are synchronised
        again."""
        self.provider.booking_hold_hours = 24
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        # Post-processing runs from a cron or a webhook, outside the shop's
        # context
        order = self.env["sale.order"].browse(self.order.id)
        self.assertFalse(order.env.context.get("website_id"))
        with self.freeze(at(12, 15)):
            order.with_context(tracking_disable=True).action_quotation_sent()
            order.order_line._sync_resource_bookings()
        self.assertEqual(self.order.state, "sent")
        self.assertEqual(self.booking.state, "scheduled")
        self.assertEqual(self.booking.expiration, at(12, 10, days=1))

    def test_89_no_change_on_failure(self):
        """Test 89 (R108): the transaction is cancelled, or ends in error:
        the expiration does not change."""
        self.provider.booking_hold_hours = 24
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        with self.freeze(at(12, 20)):
            tx._set_canceled()
        self.assertEqual(tx.state, "cancel")
        self.assertEqual(self.booking.expiration, at(12, 10, days=1))
        tx2 = self.make_transaction(self.order, at(12, 30))
        with self.freeze(at(12, 40)):
            tx2._set_error("Fictional error")
        self.assertEqual(self.booking.expiration, at(12, 10, days=1))

    # Two customers never get the same slot; an abandoned payment frees it

    def test_r107_slot_kept_from_another_customer(self):
        """R107: while A's payment is pending, until the very end of the
        hold, the slot stays A's: the cron does not release it and B can
        neither see it nor take it."""
        self.provider.booking_hold_hours = 24
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        # The hold ends at 2026-12-02 12:10:00; the cron releases holds
        # whose end has passed, so not at that very second.
        self.run_release_cron(at(12, 10, days=1))
        self.assertEqual(self.booking.state, "scheduled")
        self.assertEqual(self.booking.start, SLOT)
        with self.freeze(at(12, 10, days=1)):
            b_order = self.make_cart_unscheduled(self.customer_b)
            b_booking = b_order.order_line.resource_booking_ids
            day_start = utc.localize(SLOT.replace(hour=0))
            slots = b_booking._get_available_slots(
                day_start, day_start + timedelta(days=1)
            )
            offered = [
                slot.astimezone(utc).replace(tzinfo=None)
                for day in slots.values()
                for slot in day
            ]
            # The next hour is free: the calendar is offered, only A's slot
            # is missing.
            self.assertIn(SLOT + timedelta(hours=1), offered)
            self.assertNotIn(SLOT, offered)
            with self.assertRaises(ValidationError):
                b_booking.write({"start": SLOT})
                b_booking.flush_recordset()

    def test_r108_abandoned_payment_frees_slot(self):
        """R108: A's payment is cancelled; nothing changes until the hold
        ends, then the cron releases A's booking and B takes the slot."""
        self.provider.booking_hold_hours = 24
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        with self.freeze(at(12, 20)):
            tx._set_canceled()
        self.run_release_cron(at(12, 10, days=1))
        self.assertEqual(self.booking.state, "scheduled")
        self.run_release_cron(at(12, 10, 1, days=1))
        self.assertEqual(self.booking.state, "canceled")
        self.assertFalse(self.booking.meeting_id)
        b_order, b_booking = self.make_held_cart(self.customer_b, at(12, 11, days=1))
        self.assertEqual(b_booking.start, SLOT)
        self.assertTrue(b_booking.meeting_id)
        self.assertEqual(b_order.order_line.resource_booking_ids, b_booking)

    def test_r107_hold_ends_at_its_time_without_setting(self):
        """R106, R107: with 0 hours, the hold ends one hour after the
        payment started (13:00), not later: at 13:00:01 the cron frees the
        slot."""
        self.provider.booking_hold_hours = 0
        tx = self.make_transaction(self.order, at(12))
        with self.freeze(at(12, 10)):
            tx._set_pending()
        self.run_release_cron(at(13))
        self.assertEqual(self.booking.state, "scheduled")
        self.run_release_cron(at(13, 0, 1))
        self.assertEqual(self.booking.state, "canceled")

    # Helpers

    def freeze(self, when):
        return freeze_time(when)

    def make_cart_unscheduled(self, partner):
        self.product.invalidate_recordset(["resource_booking_expiration"])
        return (
            self.env["sale.order"]
            .with_context(website_id=self.website.id)
            .create(
                {
                    "website_id": self.website.id,
                    "partner_id": partner.id,
                    "order_line": [Command.create({"product_id": self.product.id})],
                }
            )
        )
