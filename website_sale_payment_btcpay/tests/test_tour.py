# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance test 102 (R10, R40, R41; M9): a visitor buys in the shop with
Bitcoin Lightning in a real browser, on a desktop and on a phone-sized
screen."""

import threading
import time

from odoo.tests import tagged

from .common import ShopBTCPayCommon

PHONE = "375x667"


@tagged("post_install", "-at_install")
class TestTour(ShopBTCPayCommon):
    def _notify_when_paid(self, stop):
        """BTCPay's side: once the invoice exists, the visitor pays it and
        BTCPay sends the signed InvoiceProcessing webhook."""
        while not stop.is_set():
            invoice = self.fake.invoices.get("INV1")
            if invoice:
                self.fake.paid["INV1"] = {"BTC-LN": "0.00010000"}
                invoice.update(
                    status="Processing",
                    additionalStatus="None",
                    paidAmount=invoice["amount"],
                )
                self.send_webhook("InvoiceProcessing", "INV1", "D1")
                return
            time.sleep(0.5)

    def _run_tour(self):
        self.fake.checkout_link_base = f"{self.base_url()}/payment/btcpay/return?i="
        stop = threading.Event()
        notifier = threading.Thread(target=self._notify_when_paid, args=(stop,))
        notifier.start()
        try:
            self.start_tour(
                self.shop_product.website_url, "website_sale_payment_btcpay_shop"
            )
        finally:
            stop.set()
            notifier.join(timeout=60)
        tx = self.env["payment.transaction"].search(
            [("sale_order_ids.website_id", "=", self.website.id)]
        )
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.payment_method_id, self.coin_ln)
        self.assertEqual(tx.btcpay_place_id.code, "shop")
        self.assertEqual(tx.sale_order_ids.partner_id.email, "pedro@ejemplo.test")
        # Only Lightning is offered by the BTCPay invoice (R8). The browser
        # runs on the real clock, so the store snapshot read at 12:00 is stale
        # and both of the coin's BTCPay ids are sent.
        self.assertEqual(
            self.fake.invoices["INV1"]["checkout"]["paymentMethods"],
            ["BTC-LN", "BTC-LNURL"],
        )

    def test_102_shop_tour(self):
        """Test 102: the visitor's journey on a desktop."""
        self._run_tour()

    def test_102_shop_tour_phone(self):
        """Test 102: the same journey on a phone-sized screen."""
        self.browser_size = PHONE
        self.touch_enabled = True
        self._run_tour()
