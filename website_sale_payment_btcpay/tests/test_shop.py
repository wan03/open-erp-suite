# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance test 79 of specs/payment_btcpay_coins.md (section 15.9, module
M9) and the shop's own pages of test 102, through HTTP: the place «Tienda en
línea», the coins of the shop's payment step, no second payment while one
confirms, and the status and confirmation pages in Spanish."""

from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW
from odoo.addons.sale_payment_btcpay.tests.common import CONFIRMING_REFUSAL, LOGGERS

from .common import ShopBTCPayCommon

PENDING_LN = (
    "Recibimos su pago en Bitcoin Lightning. La red lo está confirmando; esto "
    "puede tardar unos minutos."
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestShop(ShopBTCPayCommon):
    @mute_logger(*LOGGERS)
    def test_79_shop_place(self):
        """Test 79 (R101, R14, M9): a shop order is placed `shop`; Bitcoin
        Lightning removed from place `shop` is not offered at /shop/payment
        while S1's portal page still offers it; a shop order paid later from
        the portal stays `shop`."""
        cart = self.shop_cart()
        self.assertEqual(cart.website_id, self.website)
        self.assertEqual(cart.amount_total, 590.0)
        self.assertEqual(
            self.shop_coins(),
            self.coin_btc | self.coin_ln | self.coin_tron | self.coin_xmr,
        )
        self.remove_place(self.coin_ln, "shop")
        self.assertNotIn(self.coin_ln, self.shop_coins())
        # R6: the bounds apply to the amount of the cart (DOP 590.00).
        self.availability(self.coin_btc).maximum_amount = 500.0
        self.assertNotIn(self.coin_btc, self.shop_coins())
        self.availability(self.coin_btc).maximum_amount = 600.0
        self.assertIn(self.coin_btc, self.shop_coins())

        tx = self.tx_of(self.create_shop_tx(cart, self.coin_tron))
        self.assertEqual(tx.sale_order_ids, cart)
        self.assertEqual(tx.btcpay_place_id.code, "shop")
        later = self.tx_of(self.create_order_tx(cart, self.coin_tron))
        self.assertEqual(later.btcpay_place_id.code, "shop")
        # A coin not allowed in the shop is refused there (R17).
        answer = self.create_shop_tx(cart, self.coin_ln, raw=True)
        self.assertIn(
            "Esta moneda no está disponible para este pago.",
            answer["error"]["data"]["message"],
        )
        # S1, without a website, keeps the coins of place `quotation`.
        self.assertIn(self.coin_ln, self.order_coins(self.s1))

    @mute_logger(*LOGGERS)
    def test_shop_order_not_paid_twice(self):
        """R102: while the crypto payment of a shop order confirms, the shop's
        transaction route refuses a second payment."""
        cart = self.shop_cart()
        tx = self.pay_shop(cart, self.coin_ln)
        self.processing_aside(tx, "BTC-LN", "0.00010000")
        self.assertEqual(tx.state, "pending")
        self.assertFalse(cart._has_to_be_paid())
        answer = self.create_shop_tx(cart, self.coin_tron, raw=True)
        self.assertIn(CONFIRMING_REFUSAL, answer["error"]["data"]["message"])
        self.assertEqual(cart.transaction_ids, tx)

    @mute_logger(*LOGGERS)
    def test_102_pending_pages_in_spanish(self):
        """Test 102 (R40, R41): after the pending webhook, the status page and
        the shop's confirmation page say, in Spanish, that the network is
        confirming the Lightning payment, not the provider's static text."""
        cart = self.shop_cart()
        tx = self.pay_shop(cart, self.coin_ln)
        self.processing_aside(tx, "BTC-LN", "0.00010000")
        self.assertEqual(tx.state, "pending")
        status = self.url_open("/payment/status")
        self.assertEqual(status.status_code, 200)
        self.assertIn(PENDING_LN, status.text)
        response = self.url_open("/shop/payment/validate", allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/shop/confirmation"))
        page = self.url_open("/shop/confirmation").text
        self.assertIn("o_btcpay_shop_status", page)
        self.assertIn(PENDING_LN, page)
        pending_msg = self.b1.pending_msg
        if pending_msg:
            self.assertNotIn(str(pending_msg), page)

    @mute_logger(*LOGGERS)
    def test_shop_confirmation_when_done(self):
        """R41: once the payment is confirmed, the confirmation page thanks the
        customer in Spanish."""
        cart = self.shop_cart()
        tx = self.pay_shop(cart, self.coin_ln)
        self.processing_aside(tx, "BTC-LN", "0.00010000")
        invoice_id = tx.btcpay_invoiceId
        self.fake.set_invoice(invoice_id, status="Settled", additionalStatus="None")
        self.webhook_aside("InvoiceSettled", invoice_id, "D2")
        self.assertEqual(tx.state, "done")
        self.url_open("/shop/payment/validate")
        page = self.url_open("/shop/confirmation").text
        self.assertIn("Pago confirmado. ¡Gracias!", page)
