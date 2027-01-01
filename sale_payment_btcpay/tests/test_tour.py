# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R101, R102, R40, R41: a customer pays a quotation of the portal with
Bitcoin in a real browser, on a desktop and on a phone-sized screen."""

import threading
import time

import requests

from odoo.tests import tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME

from odoo.addons.payment_btcpay_coins.tests.common import sign

from .common import SaleBTCPayCommon

PHONE = "375x667"


@tagged("post_install", "-at_install")
class TestTour(SaleBTCPayCommon):
    def _notify_when_paid(self, stop):
        """BTCPay's side: once the invoice exists, the customer pays it and
        BTCPay sends the signed InvoiceProcessing webhook."""
        while not stop.is_set():
            invoice = self.fake.invoices.get("INV1")
            if invoice:
                self.fake.paid["INV1"] = {"BTC-CHAIN": "0.00100000"}
                invoice.update(
                    status="Processing",
                    additionalStatus="None",
                    paidAmount=invoice["amount"],
                )
                body = self.webhook_body("InvoiceProcessing", "INV1", "D1")
                # Sent like the browser's requests, with the test cursor cookie
                # (the test lock belongs to the test's thread).
                requests.post(
                    f"{self.base_url()}/payment/btcpay/webhook",
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "BTCPay-Sig": sign(body),
                    },
                    cookies={TEST_CURSOR_COOKIE_NAME: self.http_request_key},
                    timeout=30,
                )
                return
            time.sleep(0.5)

    def _run_tour(self):
        self.fake.checkout_link_base = f"{self.base_url()}/payment/btcpay/return?i="
        stop = threading.Event()
        notifier = threading.Thread(target=self._notify_when_paid, args=(stop,))
        notifier.start()
        try:
            self.start_tour(
                self.s1.get_portal_url(), "sale_payment_btcpay_quotation", login="u1"
            )
        finally:
            stop.set()
            notifier.join(timeout=60)
        tx = self.env["payment.transaction"].search(
            [("sale_order_ids", "in", self.s1.ids)]
        )
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.payment_method_id, self.coin_btc)
        self.assertEqual(tx.btcpay_place_id.code, "quotation")
        self.assertFalse(self.s1._has_to_be_paid())

    def test_quotation_tour(self):
        """R101, R102, R40, R41: pay S1 with Bitcoin and land back on S1,
        which says the payment is being confirmed and offers no pay button."""
        self._run_tour()

    def test_quotation_tour_phone(self):
        """The same journey on a phone-sized screen."""
        self.browser_size = PHONE
        self.touch_enabled = True
        self._run_tour()
