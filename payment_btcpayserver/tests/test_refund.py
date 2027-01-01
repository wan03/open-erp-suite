# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Refunds: full, partial, twice, more than was paid, and the payout
webhooks. The docstrings cite the points of issue #222."""

import json

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon

from .common import BTCPayCommon, sign

_CONTROLLER = "odoo.addons.payment_btcpayserver.controllers.main"
_TX_MODEL = "odoo.addons.payment_btcpayserver.models.payment_transaction"
_PAYMENT_TX = "odoo.addons.payment.models.payment_transaction"
_ALL_LOGGERS = (_CONTROLLER, _TX_MODEL, _PAYMENT_TX)


class BTCPayRefundCase(BTCPayCommon, PaymentHttpCommon):
    def setUp(self):
        super().setUp()
        self.amount = 100.0
        self.tx = self._create_transaction("redirect", amount=100.0)
        self.invoice = self._create_btcpay_invoice(self.tx)
        self.fake.set_invoice(self.invoice["id"], status="Settled")
        self.tx._set_done()

    def _refund(self, amount=None):
        self.tx.action_refund(amount_to_refund=amount)
        return self.tx.child_transaction_ids.sorted("id")[-1:]

    def _refund_requests(self):
        return self.fake.calls_to("POST", "/refund")


@tagged("post_install", "-at_install")
class TestBTCPayRefund(BTCPayRefundCase):
    @mute_logger(*_ALL_LOGGERS)
    def test_full_refund_variant(self):
        """#222 (3): the full refund uses the variant chosen on the provider."""
        self.btcpay.btcpay_refund_variant = "RateThen"
        self._refund()
        self.assertEqual(self._refund_requests()[0][2]["refundVariant"], "RateThen")

    @mute_logger(*_ALL_LOGGERS)
    def test_partial_refund(self):
        """#222 (3, 5): a partial refund is a custom amount in the transaction
        currency."""
        refund = self._refund(30.0)
        self.assertEqual(refund.amount, -30.0)
        payload = self._refund_requests()[0][2]
        self.assertEqual(payload["refundVariant"], "Custom")
        self.assertEqual(float(payload["customAmount"]), 30.0)
        self.assertEqual(payload["customCurrency"], "EUR")
        self.assertEqual(refund.state, "pending")

    @mute_logger(*_ALL_LOGGERS)
    def test_refund_more_than_paid(self):
        """#222 (5): a refund of more than was paid is refused without asking
        BTCPay."""
        refund = self._refund(100.01)
        self.assertEqual(refund.state, "error")
        self.assertFalse(self._refund_requests())

    # === payouts === #

    def _payout_webhook(self, refund, state, event="PayoutUpdated", provider=None):
        provider = provider or self.btcpay
        body = json.dumps(
            {
                "type": event,
                "storeId": provider.btcpay_store_id,
                "payoutId": "Payout1",
                "pullPaymentId": refund.provider_reference,
                "payoutState": state,
            }
        ).encode()
        response = self.url_open(
            "/payment/btcpay/webhook",
            data=body,
            headers={"BTCPay-Sig": sign(body, provider.btcpay_webhook_secret)},
            method="POST",
        )
        self.env.invalidate_all()
        return response

    @mute_logger(*_ALL_LOGGERS)
    def test_payout_completed(self):
        """#222 (3): the refund is done when BTCPay reports its payout
        completed; intermediate payout states are noted on the refund."""
        refund = self._refund()
        self._payout_webhook(refund, "AwaitingPayment", "PayoutApproved")
        self.assertEqual(refund.state, "pending")
        self.assertIn("AwaitingPayment", refund.state_message)
        self.assertEqual(self._payout_webhook(refund, "Completed").status_code, 200)
        self.assertEqual(refund.state, "done")

    @mute_logger(*_ALL_LOGGERS)
    def test_payout_cancelled(self):
        """#222 (3): a cancelled payout leaves the refund pending with a
        message for the operator."""
        refund = self._refund()
        self._payout_webhook(refund, "Cancelled")
        self.assertEqual(refund.state, "pending")
        self.assertIn("cancelled", refund.state_message)

    @mute_logger(*_ALL_LOGGERS)
    def test_payout_of_another_provider(self):
        """#222 (6): a payout webhook signed for another provider does not
        complete this provider's refund."""
        refund = self._refund()
        company_b = self._create_company_with_bank("Compañía B")
        provider_b = self._btcpay_provider_for(company_b, "StoreFakeB3", "key-b3")
        self._payout_webhook(refund, "Completed", provider=provider_b)
        self.assertEqual(refund.state, "pending")


@tagged("at_install", "-post_install")
class TestBTCPayRefundOwnRequests(BTCPayRefundCase):
    """The refund this module asks BTCPay for, which a module built on it may
    change on purpose (payment_btcpay_refund offers only the payout method of
    the coin the customer used, its spec's R80; refuses a refund while
    another one of the payment is in progress, R87; and refunds by hand what
    BTCPay refuses, R92). These tests run at install, which Odoo does right
    after loading this module and before any module that depends on it: they
    check this module's behaviour whatever else is installed (#310, as #295
    did for the checkout and the webhook)."""

    @mute_logger(*_ALL_LOGGERS)
    def test_full_refund(self):
        """#222 (3, 5): a full refund asks BTCPay for a pull payment in the
        configured variant, offering every enabled payout method of the store
        (any coin); the refund waits for the customer with the claim link."""
        refund = self._refund()
        self.assertEqual(refund.amount, -100.0)
        (call,) = self._refund_requests()
        self.assertIn(f"/invoices/{self.invoice['id']}/refund", call[1])
        self.assertEqual(call[2]["refundVariant"], "Fiat")
        self.assertEqual(call[2]["payoutMethods"], ["BTC-CHAIN", "BTC-LN", "LTC-CHAIN"])
        self.assertEqual(refund.state, "pending")
        pull_payment = self.fake.pull_payments[refund.provider_reference]
        self.assertEqual(refund.btcpay_refund_link, pull_payment["viewLink"])

    @mute_logger(*_ALL_LOGGERS)
    def test_refund_twice(self):
        """#222 (5): a second full refund while the first one is pending is
        refused without asking BTCPay; partial refunds add up to the paid
        amount and no further."""
        self._refund()
        second = self._refund()
        self.assertEqual(second.state, "error")
        self.assertIn("refund", second.state_message)
        self.assertEqual(len(self._refund_requests()), 1)

    @mute_logger(*_ALL_LOGGERS)
    def test_partial_refunds_up_to_the_paid_amount(self):
        """#222 (5): partial refunds are accepted while they stay within the
        paid amount."""
        self.assertEqual(self._refund(60.0).state, "pending")
        self.assertEqual(self._refund(40.0).state, "pending")
        third = self._refund(0.01)
        self.assertEqual(third.state, "error")
        self.assertEqual(len(self._refund_requests()), 2)

    @mute_logger(*_ALL_LOGGERS)
    def test_failed_refund_does_not_block_a_retry(self):
        """#222 (3): a refund BTCPay refused is in error and does not count
        against the refundable amount."""
        self.fake.failures[("POST", "/refund")] = 422
        failed = self._refund()
        self.assertEqual(failed.state, "error")
        del self.fake.failures[("POST", "/refund")]
        self.assertEqual(self._refund().state, "pending")

    @mute_logger(*_ALL_LOGGERS)
    def test_refund_without_store_methods(self):
        """#222 (3): when the store's methods cannot be listed the refund is
        still requested, letting BTCPay choose."""
        self.fake.failures[("GET", "/payment-methods")] = 500
        refund = self._refund()
        self.assertEqual(refund.state, "pending")
        self.assertNotIn("payoutMethods", self._refund_requests()[0][2])
