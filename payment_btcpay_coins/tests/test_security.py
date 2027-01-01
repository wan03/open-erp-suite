# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Webhook hardening and secrets (spec section 7; acceptance tests 39-44)."""

import logging
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import API_KEY, NOW, WEBHOOK_SECRET, BTCPayCoinsHttpCommon, sign

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpayserver.models.payment_transaction",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
)

# The exact body of acceptance test 40 and its published signature.
BODY_40 = (
    b'{"deliveryId":"D1","webhookId":"WH1","originalDeliveryId":"D1",'
    b'"isRedelivery":false,"type":"InvoiceSettled","timestamp":1796126400,'
    b'"storeId":"STORE1","invoiceId":"INV1","metadata":{"orderId":"S00001-1"},'
    b'"manuallyMarked":false,"overPaid":false}'
)
SIG_40 = "sha256=8bf5e6d816139673165f97a40056636c3e95e249d66c98dfdcc5c5bcb848218d"


class _Collect(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestSecurity(BTCPayCoinsHttpCommon):
    def setUp(self):
        super().setUp()
        self.tx = self.pay(self.f1, self.coin_btc)
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0004"}
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="None", paidAmount="2360.00"
        )
        self.fake.calls = []

    def deliveries(self):
        return self.env["payment.btcpay.delivery"].search(
            [("provider_id", "=", self.b1.id)]
        )

    @mute_logger(*_LOGGERS)
    def test_39_size_limit(self):
        """Test 39 (R61): a body over 64 KiB is refused before anything."""
        body = b'{"padding":"' + b"x" * 69980 + b'"}'
        self.assertEqual(len(body), 69994)
        response = self.post_webhook(body)
        self.assertEqual(response.status_code, 413)
        self.assertFalse(self.fake.calls)

    @mute_logger(*_LOGGERS)
    def test_40_signature_and_duplicates(self):
        """Test 40 (A4, R62): the published signature is accepted and the
        delivery logged; a wrong digit is refused; the same delivery, or a
        redelivery of it, is not processed again."""
        self.assertEqual(sign(BODY_40, WEBHOOK_SECRET), SIG_40)
        bad = SIG_40[:-1] + ("e" if SIG_40[-1] != "e" else "f")
        response = self.post_webhook(BODY_40, signature=bad)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.deliveries())
        response = self.post_webhook(BODY_40, signature=SIG_40)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tx.state, "done")
        log = self.deliveries()
        self.assertEqual(len(log), 1)
        self.assertEqual(
            (log.original_delivery_id, log.delivery_id, log.event_type),
            ("D1", "D1", "InvoiceSettled"),
        )
        self.assertEqual((log.btcpay_invoice_id, log.result), ("INV1", "processed"))
        gets = len(self.fake.calls_to("GET", "/invoices/INV1"))
        response = self.post_webhook(BODY_40, signature=SIG_40)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.fake.calls_to("GET", "/invoices/INV1")), gets)
        redelivery = BODY_40.replace(
            b'"deliveryId":"D1"', b'"deliveryId":"D2"'
        ).replace(b'"isRedelivery":false', b'"isRedelivery":true')
        response = self.post_webhook(redelivery)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.fake.calls_to("GET", "/invoices/INV1")), gets)
        self.assertEqual(self.deliveries().delivery_id, "D2")

    @mute_logger(*_LOGGERS)
    def test_41_failed_processing_is_retried(self):
        """Test 41 (R62): a delivery that could not be processed is not logged
        and is processed when BTCPay delivers it again."""
        self.fake.failures[("GET", "/invoices/INV1")] = 500
        body = self.webhook_body("InvoiceSettled", "INV1", "D1")
        response = self.post_webhook(body)
        self.assertGreaterEqual(response.status_code, 500)
        self.assertFalse(self.deliveries())
        self.assertEqual(self.tx.state, "draft")
        del self.fake.failures[("GET", "/invoices/INV1")]
        response = self.post_webhook(body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tx.state, "done")
        self.assertEqual(len(self.deliveries()), 1)

    @mute_logger(*_LOGGERS)
    def test_41_refused_delivery_is_processed_when_delivered_again(self):
        """Test 41 (R62), #295: a delivery the base refuses without processing
        it (here its invoice is not bound to the transaction yet, as when the
        webhook overtakes the commit of the checkout) is answered 200 but not
        logged as processed; delivered again once the invoice is bound, it is
        processed."""
        self.tx.btcpay_invoiceId = False
        response = self.post_webhook(self.webhook_body("InvoiceSettled", "INV1", "D1"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tx.state, "draft")
        self.assertFalse(self.deliveries())
        self.tx.btcpay_invoiceId = "INV1"
        redelivery = self.webhook_body("InvoiceSettled", "INV1", "D2", original="D1")
        self.assertEqual(self.post_webhook(redelivery).status_code, 200)
        self.assertEqual(self.tx.state, "done")
        log = self.deliveries()
        self.assertEqual(len(log), 1)
        self.assertEqual(
            (log.original_delivery_id, log.delivery_id, log.result),
            ("D1", "D2", "processed"),
        )

    @mute_logger(*_LOGGERS)
    def test_42_replay(self):
        """Test 42 (R63, R64): an old body sent again re-applies the current
        state only; status data in the body is ignored."""
        self.W("InvoiceSettled", "INV1")
        self.assertEqual(self.tx.state, "done")
        self.W("InvoiceProcessing", "INV1", delivery="D7")
        self.assertEqual(self.tx.state, "done")
        self.assertFalse(self.reviews(self.tx))
        tx2 = self.pay(self.f4, self.coin_btc)
        self.W(
            "InvoiceSettled",
            tx2.btcpay_invoiceId,
            status="Settled",
            paidAmount="1180.00",
            additionalStatus="None",
        )
        self.assertEqual(tx2.state, "draft")

    @mute_logger(*_LOGGERS)
    def test_44_no_secret_in_logs(self):
        """Test 44 (R67): the connection test writes neither the API key nor
        the webhook secret to the logs, even when BTCPay fails."""
        self.fake.failures[("GET", "/stores/STORE1")] = 500
        handler = _Collect()
        logger = logging.getLogger("odoo.addons")
        level = logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        try:
            with self.assertRaises(UserError):
                self.b1.with_user(self.admin).action_btcpay_test_connection()
        finally:
            logger.removeHandler(handler)
            logger.setLevel(level)
        text = "\n".join(handler.lines)
        self.assertNotIn(API_KEY, text)
        self.assertNotIn(WEBHOOK_SECRET, text)

    def test_44_no_secret_in_logs_through_a_payment(self):
        """Test 44 (R67), #295: with this module installed, the API key and
        the webhook secret stay out of the logs of every addon, not only the
        base's, through the reading of the store's coins (R4), a checkout, the
        webhooks of the payment, a duplicate and a refused delivery, and a
        change of credentials that BTCPay refuses."""
        new_key, new_secret = "TEST-API-KEY-0002", "test-webhook-secret-0002"
        with self.assertLogs("odoo.addons", "DEBUG") as logs:
            self.b1._btcpay_try_refresh_store_methods()
            tx = self.pay(self.f4, self.coin_btc)
            self.processing(tx)
            self.settle(tx)
            self.assertEqual(tx.state, "done")
            self.W("InvoiceSettled", tx.btcpay_invoiceId, delivery="D2")
            self.W("InvoiceSettled", "INV404", delivery="D9")
            self.b1.with_context(btcpay_skip_webhook_sync=True).write(
                {"btcpay_api_key": new_key, "btcpay_webhook_secret": new_secret}
            )
        output = "\n".join(logs.output)
        for secret in (API_KEY, WEBHOOK_SECRET, new_key, new_secret):
            self.assertNotIn(secret, output)

    def test_62_cleanup(self):
        """R62: delivery-log rows older than 90 days are deleted daily."""
        # Rows are written by the system only (R62): create them as such.
        Delivery = self.env["payment.btcpay.delivery"].sudo()
        old = Delivery.create(
            {
                "provider_id": self.b1.id,
                "original_delivery_id": "OLD",
                "delivery_id": "OLD",
                "result": "processed",
                "received_at": fields.Datetime.now() - timedelta(days=91),
            }
        )
        recent = Delivery.create(
            {
                "provider_id": self.b1.id,
                "original_delivery_id": "NEW",
                "delivery_id": "NEW",
                "result": "processed",
                "received_at": fields.Datetime.now() - timedelta(days=89),
            }
        )
        Delivery._cron_cleanup()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
