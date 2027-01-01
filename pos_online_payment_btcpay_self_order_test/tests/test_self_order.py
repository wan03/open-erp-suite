# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Self-order with BTCPay coins: acceptance test 83 of the spec (R113) and the
place `self_order` (R110, R16)."""

from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.payment_btcpay_coins.tests.common import NOW
from odoo.addons.pos_online_payment_btcpay.tests.common import PosBTCPayCommon

LN_PAID = "0.00010000"  # DOP 590.00 at BTC_DOP 5,900,000.00


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestSelfOrder(PosBTCPayCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.po2 = cls._create_pos_order("00001-001-0002")
        # An order of the kiosk, as the self-order app saves it.
        cls.po2.sudo().source = "kiosk"

    def kiosk_statuses(self, sent, order):
        return [
            message["status"]
            for message in self.bus_messages(sent, self.caja1, "ONLINE_PAYMENT_STATUS")
            if message.get("order_id") == order.id
        ]

    def test_110_self_order_place(self):
        """R110, R16: an order of the kiosk is placed `self_order`; the coins
        offered are those of that place."""
        tx = self.pos_pay(self.po2, self.coin_ln)
        self.assertEqual(tx.btcpay_place_id.code, "self_order")
        self.remove_place(self.coin_ln, "self_order")
        context = self.pos_payment_context(self.po2)
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertEqual(offered, self.coin_tron)
        # The till's order keeps its own place, `pos`.
        context = self.pos_payment_context(self.po1)
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertEqual(offered, self.coin_ln | self.coin_tron)

    def test_110_mobile_order(self):
        """R16: an order made on the customer's phone is `self_order` too."""
        self.po2.sudo().source = "mobile"
        tx = self.pos_pay(self.po2, self.coin_tron)
        self.assertEqual(tx.btcpay_place_id.code, "self_order")

    def test_83_pending_is_progress(self):
        """Test 83 (R113): for the kiosk order PO2, the pending transaction is
        notified as `progress`, when it becomes pending and when the phone
        comes back to the confirmation page; never as `fail`."""
        tx = self.pos_pay(self.po2, self.coin_ln)
        with self.capture_bus() as sent:
            self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "pending")
        self.assertEqual(self.kiosk_statuses(sent, self.po2), ["progress"])
        with self.capture_bus() as sent:
            page = self.open_phone(self.confirmation_url(self.po2, tx)).text
        self.assertIn("Pago recibido. Esperando la confirmación de la red…", page)
        self.assertEqual(self.kiosk_statuses(sent, self.po2), ["progress"])

    def test_83_confirmed_is_success(self):
        """R113, R111: once confirmed, the kiosk hears `success` as Community
        tells it, and the order is paid."""
        tx = self.pos_pay(self.po2, self.coin_ln)
        self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        with self.capture_bus() as sent:
            self.open_phone(self.confirmation_url(self.po2, tx))
        self.assertIn("success", self.kiosk_statuses(sent, self.po2))
        self.assertNotIn("fail", self.kiosk_statuses(sent, self.po2))
        self.env.invalidate_all()
        self.assertEqual(self.po2.state, "paid")

    def test_83_expired_is_still_fail(self):
        """R113, R119: a crypto payment that expired unpaid is still reported
        as `fail`, as Community does for any failed payment."""
        tx = self.pos_pay(self.po2, self.coin_ln)
        self.expire(tx)
        with self.capture_bus() as sent:
            self.open_phone(self.confirmation_url(self.po2, tx))
        self.assertEqual(self.kiosk_statuses(sent, self.po2), ["fail"])

    def test_115_orphan_kiosk_payment(self):
        """R115: a kiosk order cancelled before its payment settles gets an
        `orphan` review, and the payment is not added to it."""
        tx = self.pos_pay(self.po2, self.coin_ln)
        self.po2.action_pos_order_cancel()
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.post_process(tx)
        self.assertFalse(self.po2.payment_ids)
        self.assertEqual(self.reviews(tx).kind, "orphan")
