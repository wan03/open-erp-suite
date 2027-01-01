# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance test 101 (R10, R40, R41): a customer pays an invoice of the
portal with Bitcoin in a real browser."""

import threading
import time

import requests

from odoo.tests import tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME

from .common import BTCPayCoinsHttpCommon, sign


@tagged("post_install", "-at_install")
class TestTour(BTCPayCoinsHttpCommon):
    def _notify_when_paid(self, stop):
        """BTCPay's side: once the invoice exists, the customer pays it and
        BTCPay sends the signed InvoiceProcessing webhook."""
        while not stop.is_set():
            invoice = self.fake.invoices.get("INV1")
            if invoice:
                self.fake.paid["INV1"] = {"BTC-CHAIN": "0.00040000"}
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

    def test_101_invoice_tour(self):
        """Test 101 (R10, R40, R41): the four coins with their lines; after the
        pending webhook the customer is back on the invoice, which says the
        network is confirming the payment."""
        self.fake.checkout_link_base = f"{self.base_url()}/payment/btcpay/return?i="
        self._set_snapshot(["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"], None)
        stop = threading.Event()
        notifier = threading.Thread(target=self._notify_when_paid, args=(stop,))
        notifier.start()
        try:
            self.start_tour(
                self.f1.get_portal_url(), "payment_btcpay_coins_invoice", login="u1"
            )
        finally:
            stop.set()
            notifier.join(timeout=60)
        tx = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.f1.ids)]
        )
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.payment_method_id, self.coin_btc)
