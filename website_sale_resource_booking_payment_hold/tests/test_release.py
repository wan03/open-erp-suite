# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R109: a payment that arrives after the booking was released (acceptance
test 90)."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged

from .common import MODULE, SLOT, HoldCommon, at

SPANISH = (
    "El pago llegó, pero la reserva {} ya se había liberado. Reprograme la "
    "cita con el cliente o devuélvale el pago."
)


@tagged("post_install", "-at_install")
class TestPaymentAfterRelease(HoldCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_ES"], overwrite=True
        )
        (cls.salesperson | cls.therapist).write({"lang": "es_ES"})
        cls.provider.booking_hold_hours = 0

    def pay_late(self, salesperson=True):
        """W1 held at 11:30, payment started at 12:00 and pending at 12:10;
        the cron releases the booking at 13:01 and B takes the slot at
        13:05; the payment is done at 13:30."""
        order, booking = self.make_held_cart(
            self.customer_a, at(11, 30), salesperson=salesperson
        )
        tx = self.make_transaction(order, at(12))
        with freeze_time(at(12, 10)):
            tx._set_pending()
        self.run_release_cron(at(13, 1))
        self.assertEqual(booking.state, "canceled")
        name = booking.display_name
        __, b_booking = self.make_held_cart(self.customer_b, at(13, 5))
        with freeze_time(at(13, 30)):
            tx._set_done()
            # What Community's post-processing of a done payment does for a
            # sale order (sale's `_post_process`)
            tx._check_amount_and_confirm_order()
        return order, booking, b_booking, name

    def notices(self, order):
        return order.message_ids.filtered(
            lambda message: "ya se había liberado" in (message.body or "")
        )

    def test_90_payment_after_release(self):
        """Test 90 (R109): W1 is confirmed; its chatter and an activity for
        its salesperson say that the payment arrived after the booking was
        released. B keeps the slot: two customers never share it."""
        order, booking, b_booking, name = self.pay_late()
        self.assertEqual(order.state, "sale")
        text = SPANISH.format(name)
        notices = self.notices(order)
        self.assertEqual(len(notices), 1)
        self.assertIn(text, notices.body)
        activity = order.activity_ids
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.salesperson)
        self.assertIn(text, activity.note)
        # A's booking has no slot any more; B's has it
        self.assertFalse(booking.start)
        self.assertFalse(booking.meeting_id)
        self.assertEqual(b_booking.start, SLOT)
        self.assertEqual(b_booking.state, "scheduled")
        self.assertTrue(b_booking.meeting_id)

    def test_r109_without_salesperson(self):
        """R109: an order without salesperson (the shop gives confirmed
        orders the website's salesperson, and this website has none): the
        activity goes to the person who works in the booked resources (the
        booking type has no responsible user of its own; question in the
        PR)."""
        self.website.salesperson_id = False
        order, __, __, __ = self.pay_late(salesperson=False)
        self.assertFalse(order.user_id)
        self.assertEqual(order.state, "sale")
        self.assertEqual(len(self.notices(order)), 1)
        self.assertEqual(order.activity_ids.user_id, self.therapist)

    def test_r109_paid_in_time_no_notice(self):
        """R109: a payment that arrives while the booking is held confirms
        the order and the booking keeps its slot, with no notice."""
        order, booking = self.make_held_cart(self.customer_a, at(11, 30))
        tx = self.make_transaction(order, at(12))
        with freeze_time(at(12, 30)):
            tx._set_done()
            tx._check_amount_and_confirm_order()
        self.assertEqual(order.state, "sale")
        self.assertFalse(self.notices(order))
        self.assertFalse(order.activity_ids)
        self.assertEqual(booking.start, SLOT)
        self.assertEqual(booking.state, "confirmed")

    def test_r109_surplus_booking_no_notice(self):
        """R109: a booking cancelled because the visitor lowered the
        quantity in the cart was not released by a hold, so no notice."""
        self.product.invalidate_recordset(["resource_booking_expiration"])
        with freeze_time(at(11, 30)):
            order = self.make_cart_of(self.customer_a, qty=2)
            order.order_line.product_uom_qty = 1
            bookings = order.order_line.with_context(
                active_test=False
            ).resource_booking_ids
            self.assertEqual(len(bookings), 2)
            kept = bookings.filtered("active")
            kept.write({"start": SLOT})
        tx = self.make_transaction(order, at(12))
        with freeze_time(at(12, 30)):
            tx._set_done()
            tx._check_amount_and_confirm_order()
        self.assertEqual(order.state, "sale")
        self.assertFalse(self.notices(order))
        self.assertFalse(order.activity_ids)

    def make_cart_of(self, partner, qty):
        return (
            self.env["sale.order"]
            .with_context(website_id=self.website.id)
            .create(
                {
                    "website_id": self.website.id,
                    "partner_id": partner.id,
                    "user_id": self.salesperson.id,
                    "order_line": [
                        Command.create(
                            {"product_id": self.product.id, "product_uom_qty": qty}
                        )
                    ],
                }
            )
        )
