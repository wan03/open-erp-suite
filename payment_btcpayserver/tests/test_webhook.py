# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Webhook: invoice states, amount checks, signatures, unknown invoices and
multi-company. The docstrings cite the points of issue #222."""

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon

from .common import BTCPayCommon, sign

_CONTROLLER = "odoo.addons.payment_btcpayserver.controllers.main"
_TX_MODEL = "odoo.addons.payment_btcpayserver.models.payment_transaction"
_PAYMENT_TX = "odoo.addons.payment.models.payment_transaction"
_PROVIDER_MODEL = "odoo.addons.payment_btcpayserver.models.payment_provider"
_ALL_LOGGERS = (_CONTROLLER, _TX_MODEL, _PAYMENT_TX, _PROVIDER_MODEL)


class BTCPayWebhookCase(BTCPayCommon, PaymentHttpCommon):
    def setUp(self):
        super().setUp()
        self.tx = self._create_transaction("redirect")
        self.invoice = self._create_btcpay_invoice(self.tx)

    def _post_webhook(self, body, signature="sign", secret=None, headers=None):
        headers = dict(headers or {}, **{"Content-Type": "application/json"})
        if signature == "sign":
            signature = sign(body, secret or self.btcpay.btcpay_webhook_secret)
        if signature is not None:
            headers["BTCPay-Sig"] = signature
        response = self.url_open(
            "/payment/btcpay/webhook", data=body, headers=headers, method="POST"
        )
        self.env.invalidate_all()
        return response

    def _notify(self, status, additional="None", event="InvoiceSettled", tx=None):
        tx = tx or self.tx
        self.fake.set_invoice(
            tx.btcpay_invoiceId, status=status, additionalStatus=additional
        )
        response = self._post_webhook(
            self._webhook_body(tx.btcpay_invoiceId, event, provider=tx.provider_id)
        )
        self.assertEqual(response.status_code, 200)
        return response


@tagged("post_install", "-at_install")
class TestBTCPayWebhook(BTCPayWebhookCase):
    # === amount and currency === #

    @mute_logger(*_ALL_LOGGERS)
    def test_amount_mismatch_sets_error(self):
        """#222 (5): an invoice for another amount never confirms the
        transaction."""
        self.fake.set_invoice(self.invoice["id"], amount="1.00")
        self._notify("Settled")
        self.assertEqual(self.tx.state, "error")

    @mute_logger(*_ALL_LOGGERS)
    def test_currency_mismatch_sets_error(self):
        """#222 (5): an invoice in another currency never confirms the
        transaction."""
        self.fake.set_invoice(self.invoice["id"], currency="USD")
        self._notify("Settled")
        self.assertEqual(self.tx.state, "error")

    @mute_logger(*_ALL_LOGGERS)
    def test_amount_mismatch_stays_in_error(self):
        """#222 (5, 6): after a mismatching notification put the transaction in
        error, the next notification of the same invoice (Settled) does not
        confirm it. Bug found in the port: the generic validation only sets
        the error from draft, pending or authorized, and "done" is allowed from
        "error"."""
        self.fake.set_invoice(self.invoice["id"], amount="1.00")
        self._notify("Processing", event="InvoiceProcessing")
        self.assertEqual(self.tx.state, "error")
        self._notify("Settled")
        self.assertEqual(self.tx.state, "error")

    # === signatures === #

    @mute_logger(*_ALL_LOGGERS)
    def test_missing_signature_is_rejected(self):
        """#222 (5, 6): a webhook without signature changes nothing."""
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        response = self._post_webhook(
            self._webhook_body(self.invoice["id"]), signature=None
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.tx.state, "draft")
        self.assertFalse(self.fake.calls_to("GET", "/invoices/"))

    @mute_logger(*_ALL_LOGGERS)
    def test_wrong_signature_is_rejected(self):
        """#222 (5, 6): a webhook signed with another secret, or whose body was
        changed after signing, changes nothing."""
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        body = self._webhook_body(self.invoice["id"])
        response = self._post_webhook(body, secret="not-the-secret")
        self.assertEqual(response.status_code, 400)
        tampered = body.replace(b"InvoiceSettled", b"InvoiceSettleD")
        response = self._post_webhook(
            tampered, signature=sign(body, self.btcpay.btcpay_webhook_secret)
        )
        self.assertEqual(response.status_code, 400)
        response = self._post_webhook(body, signature="sha256=")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.tx.state, "draft")
        self.assertFalse(self.fake.calls_to("GET", "/invoices/"))

    @mute_logger(*_ALL_LOGGERS)
    def test_replayed_webhook_of_a_replaced_invoice(self):
        """#222 (5, 6): once a new checkout replaced an expired invoice, a
        replayed webhook of the old invoice no longer selects the
        transaction."""
        old_body = self._webhook_body(self.invoice["id"])
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        self._create_btcpay_invoice(self.tx)  # the replacement
        self._post_webhook(old_body)
        self.assertEqual(self.tx.state, "draft")

    # === unknown data === #

    @mute_logger(*_ALL_LOGGERS)
    def test_unknown_invoice(self):
        """#222 (5): a signed webhook for an invoice of no transaction is
        acknowledged and changes nothing; BTCPay is not asked for it."""
        response = self._post_webhook(self._webhook_body("InvUnknown"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tx.state, "draft")
        self.assertFalse(self.fake.calls_to("GET", "/invoices/"))

    @mute_logger(*_ALL_LOGGERS)
    def test_unknown_store(self):
        """#222 (5): a webhook of a store no provider is connected to is
        refused."""
        body = self._webhook_body(self.invoice["id"], storeId="StoreUnknown")
        self.assertEqual(self._post_webhook(body).status_code, 400)

    @mute_logger(*_ALL_LOGGERS)
    def test_malformed_body(self):
        """#222 (6): a body that is not a JSON object is refused."""
        self.assertEqual(self._post_webhook(b"not json").status_code, 400)
        self.assertEqual(self._post_webhook(b"[1, 2]").status_code, 400)

    @mute_logger(*_ALL_LOGGERS)
    def test_invoice_of_another_order(self):
        """#222 (6): an invoice whose order reference is not the transaction's
        does not change the transaction."""
        self.fake.set_invoice(
            self.invoice["id"], status="Settled", metadata={"orderId": "Other-1"}
        )
        self._post_webhook(self._webhook_body(self.invoice["id"]))
        self.assertEqual(self.tx.state, "draft")

    @mute_logger(*_ALL_LOGGERS)
    def test_event_without_invoice(self):
        """#222 (3): a test delivery without invoice is acknowledged."""
        body = self._webhook_body(None, event="WebhookTest")
        self.assertEqual(self._post_webhook(body).status_code, 200)

    @mute_logger(*_ALL_LOGGERS)
    def test_btcpay_unavailable(self):
        """#222 (3): when the invoice cannot be read from BTCPay, the webhook is
        answered with an error so that BTCPay delivers it again."""
        self.fake.unreachable = True
        response = self._post_webhook(self._webhook_body(self.invoice["id"]))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.tx.state, "draft")

    # === multi-company === #

    @mute_logger(*_ALL_LOGGERS)
    def test_webhook_of_another_provider_cannot_touch_this_transaction(self):
        """#222 (6): a webhook signed for another provider (another company,
        with a BTCPay server its administrator controls) cannot confirm a
        transaction of this provider, even when it names its invoice. Bug found
        in the port: the transaction was searched among all providers."""
        company_b = self._create_company_with_bank("Compañía B")
        provider_b = self._btcpay_provider_for(company_b, "StoreFakeB2", "key-b")
        # The fake server of company B answers whatever its owner wants.
        self.fake.invoices[self.invoice["id"]].update(
            status="Settled", storeId="StoreFakeB2"
        )
        body = self._webhook_body(self.invoice["id"], provider=provider_b)
        response = self._post_webhook(body, secret=provider_b.btcpay_webhook_secret)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.tx.state, "draft")


@tagged("at_install", "-post_install")
class TestBTCPayWebhookOwnStates(BTCPayWebhookCase):
    """This module's mapping of BTCPay invoice states to transaction states,
    which a module built on it may replace on purpose (payment_btcpay_coins
    replaces it for every BTCPay transaction, its spec's A5 and R31 to R39,
    reads the facts of each notification from BTCPay, R45 and R50, and
    answers a delivery it already processed without processing it again,
    R62). These tests run at install, which Odoo does right after loading
    this module and before any module that depends on it: they check this
    module's behaviour whatever else is installed (#295)."""

    # === states === #

    @mute_logger(*_ALL_LOGGERS)
    def test_new_invoice_keeps_draft(self):
        """#222 (5): status New leaves the transaction waiting for payment."""
        self._notify("New", event="InvoiceCreated")
        self.assertEqual(self.tx.state, "draft")
        self.assertEqual(self.tx.btcpay_status, "New")

    @mute_logger(*_ALL_LOGGERS)
    def test_processing_sets_pending(self):
        """#222 (3, 5): a payment seen but not confirmed sets the transaction
        pending."""
        self._notify("Processing", event="InvoiceProcessing")
        self.assertEqual(self.tx.state, "pending")
        self.assertIn("confirmations", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_settled_sets_done(self):
        """#222 (3, 5): a settled invoice confirms the transaction, and records
        the invoice and its checkout link."""
        self._notify("Settled")
        self.assertEqual(self.tx.state, "done")
        self.assertEqual(self.tx.provider_reference, self.invoice["id"])
        self.assertEqual(self.tx.btcpay_txid, self.invoice["checkoutLink"])
        self.assertEqual(self.tx.btcpay_status, "Settled")

    @mute_logger(*_ALL_LOGGERS)
    def test_settled_after_processing(self):
        """#222 (5): the usual sequence pending -> done."""
        self._notify("Processing", event="InvoiceProcessing")
        self._notify("Settled")
        self.assertEqual(self.tx.state, "done")

    @mute_logger(*_ALL_LOGGERS)
    def test_overpaid_is_held_for_review(self):
        """#222 (3, 5): an overpaid invoice confirms the transaction with a
        message asking for a review."""
        self._notify("Settled", "PaidOver")
        self.assertEqual(self.tx.state, "done")
        self.assertEqual(self.tx.btcpay_status, "Settled/PaidOver")
        self.assertIn("overpaid", self.tx.state_message)
        self.assertIn("review", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_marked_settled(self):
        """#222 (5): an invoice marked settled in BTCPay confirms the
        transaction, saying so."""
        self._notify("Settled", "Marked")
        self.assertEqual(self.tx.state, "done")
        self.assertIn("manually marked", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_expired_cancels(self):
        """#222 (3, 5): an expired invoice cancels the transaction."""
        self._notify("Expired", event="InvoiceExpired")
        self.assertEqual(self.tx.state, "cancel")
        self.assertIn("Expired", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_late_payment_is_held_for_review(self):
        """#222 (3, 5): a payment received after expiry never confirms the
        transaction; it is canceled with a message asking for a review."""
        self._notify("Expired", "PaidLate", event="InvoiceExpired")
        self.assertEqual(self.tx.state, "cancel")
        self.assertIn("PaidLate", self.tx.state_message)
        self.assertIn("review", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_partial_payment_is_held_for_review(self):
        """#222 (5): an invoice that expired partly paid never confirms the
        transaction."""
        self._notify("New", "PaidPartial", event="InvoiceReceivedPayment")
        self.assertEqual(self.tx.state, "draft")
        self._notify("Expired", "PaidPartial", event="InvoiceExpired")
        self.assertEqual(self.tx.state, "cancel")
        self.assertIn("PaidPartial", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_late_payment_after_expiry_does_not_confirm(self):
        """#222 (3): once canceled for expiry, a later notification of the
        same invoice does not confirm the transaction."""
        self._notify("Expired", event="InvoiceExpired")
        self._notify("Expired", "PaidLate", event="InvoiceReceivedPayment")
        self.assertEqual(self.tx.state, "cancel")

    @mute_logger(*_ALL_LOGGERS)
    def test_invalid_sets_error(self):
        """#222 (3, 5): an invalid invoice sets the transaction in error."""
        self._notify("Invalid", event="InvoiceInvalid")
        self.assertEqual(self.tx.state, "error")
        self.assertIn("Invalid", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_unknown_status_sets_error(self):
        """#222 (5): a status the module does not know sets an error."""
        self._notify("Refunded", event="InvoiceSettled")
        self.assertEqual(self.tx.state, "error")
        self.assertIn("Refunded", self.tx.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_replayed_webhook_reads_the_current_state(self):
        """#222 (5, 6): a replayed webhook (same body, same signature) carries
        no state of its own: the state is read again from BTCPay, so an old
        "settled" delivery replayed later cannot confirm an invoice that is
        not settled, and a replay after settlement changes nothing."""
        body = self._webhook_body(self.invoice["id"])
        self.fake.set_invoice(self.invoice["id"], status="Processing")
        self._post_webhook(body)
        self.assertEqual(self.tx.state, "pending")
        self._post_webhook(body)
        self.assertEqual(self.tx.state, "pending")
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        self._post_webhook(body)
        self.assertEqual(self.tx.state, "done")
        last_change = self.tx.last_state_change
        self._post_webhook(body)
        self.assertEqual(self.tx.state, "done")
        self.assertEqual(self.tx.last_state_change, last_change)

    @mute_logger(*_ALL_LOGGERS)
    def test_two_providers_on_the_same_store(self):
        """#222 (6): two companies connected to the same store each get their
        own webhook; each webhook updates only its own provider's
        transactions. Bug found in the port: only the first provider of the
        store was tried, so the second one's webhooks were always refused."""
        company_b = self._create_company_with_bank("Compañía B")
        provider_b = self._btcpay_provider_for(
            company_b, self.btcpay.btcpay_store_id, "key-b2"
        )
        self.assertNotEqual(
            provider_b.btcpay_webhook_secret, self.btcpay.btcpay_webhook_secret
        )
        tx_b = self._create_transaction(
            "redirect",
            reference="B-1",
            provider_id=provider_b.id,
        )
        self._create_btcpay_invoice(tx_b)
        self.fake.set_invoice(tx_b.btcpay_invoiceId, status="Settled")
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        # Provider B's webhook names A's invoice: refused.
        body = self._webhook_body(self.invoice["id"], provider=provider_b)
        self._post_webhook(body, secret=provider_b.btcpay_webhook_secret)
        self.assertEqual(self.tx.state, "draft")
        # Provider B's webhook for B's invoice: accepted.
        body = self._webhook_body(tx_b.btcpay_invoiceId, provider=provider_b)
        response = self._post_webhook(body, secret=provider_b.btcpay_webhook_secret)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(tx_b.state, "done")
        self.assertEqual(self.tx.state, "draft")
