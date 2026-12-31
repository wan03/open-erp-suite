# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Returning money that was not accepted, from a review (spec R88, R92;
acceptance test 61)."""

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import LOGGERS, MONERO_ADDRESS, BTCPayRefundCommon

IN_PROGRESS = "Ya hay un reembolso en curso para este pago."


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestReviewRefunds(BTCPayRefundCommon):
    def underpaid(self, coin=None, method="BTC-CHAIN", paid="0.00025", value="1475.00"):
        tx = self.pay(self.f1, coin or self.coin_btc)
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: paid}
        self.fake.set_invoice(
            invoice_id,
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount=value,
        )
        self.W("InvoiceExpired", invoice_id)
        review = self.reviews(tx)
        self.assertEqual(review.kind, "underpaid")
        return tx, review

    def overpaid(self):
        tx = self.pay(self.f1, self.coin_btc)
        self.settle(
            tx, paid="0.00045000", additionalStatus="PaidOver", paidAmount="2655.00"
        )
        review = self.reviews(tx)
        self.assertEqual(review.kind, "overpaid")
        return tx, review

    @mute_logger(*LOGGERS)
    def test_61_underpaid_btcpay(self):
        """Test 61 (R88): «Devolver lo recibido» on an incomplete Bitcoin
        payment asks BTCPay for the crypto received, emails the claim link,
        books nothing, and the completed payout closes the review."""
        tx, review = self.underpaid()
        self.fake.calls = []
        review.with_user(self.acc).action_btcpay_refund()
        self.env.invalidate_all()
        calls = self.fake.refund_calls()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["url"].endswith("/invoices/INV1/refund"))
        self.assertEqual(
            calls[0]["json"],
            {"refundVariant": "RateThen", "payoutMethods": ["BTC-CHAIN"]},
        )
        self.assertEqual(review.state, "refunding")
        self.assertEqual(review.btcpay_refund_pull_payment_id, "PP1")
        self.assertFalse(self.refunds(tx))
        self.assertFalse(
            self.env["payment.transaction"].search([("operation", "=", "refund")])
        )
        bodies = self.mail_bodies(self.p1, "Reclame su reembolso")
        self.assertEqual(len(bodies), 1)
        self.assertIn("https://btcpay.ejemplo.test/pull-payments/PP1", bodies[0])
        self.payout_webhook("PP1", "AwaitingPayment")
        self.assertEqual(review.state, "refunding")
        self.payout_webhook("PP1", "Completed")
        self.assertEqual(review.state, "closed")
        # Twice, or late: nothing more happens.
        messages = len(review.message_ids)
        self.payout_webhook("PP1", "Completed")
        self.payout_webhook("PP1", "Cancelled")
        self.assertEqual(review.state, "closed")
        self.assertEqual(len(review.message_ids), messages)
        self.assertFalse(review.activity_ids.filtered(lambda a: "cancel" in a.summary))

    @mute_logger(*LOGGERS)
    def test_61_underpaid_monero_task(self):
        """Test 61 (R88): an incomplete Monero payment is returned by hand; the
        task's crypto amount is the 0.15 XMR received and cannot be
        edited; the review closes when the task is sent."""
        tx, review = self.underpaid(
            self.coin_xmr, method="XMR-CHAIN", paid="0.15000000", value="1770.00"
        )
        self.fake.calls = []
        review.with_user(self.acc).action_btcpay_refund()
        self.env.invalidate_all()
        self.assertFalse(self.fake.calls)
        task = review.btcpay_refund_task_ids
        self.assertEqual(len(task), 1)
        self.assertEqual(task.crypto_amount_fixed, 0.15)
        self.assertEqual(task.suggested_crypto_amount, 0.15)
        self.assertEqual(task.amount, 1770.0)
        self.assertEqual(task.basis, "crypto_amount")
        self.assertFalse(task.refund_transaction_id)
        self.assertEqual(task.source_transaction_id, tx)
        self.assertEqual(review.state, "refunding")
        self.assertTrue(self.mails_to(self.p1, "Indíquenos dónde devolverle su dinero"))
        with self.assertRaises(UserError):
            task.with_user(self.acc).crypto_amount_fixed = 0.2
        self.assertEqual(task.crypto_amount_fixed, 0.15)
        task.with_user(self.acc).address = MONERO_ADDRESS
        self.env["payment.btcpay.refund.send"].with_user(self.acc).create(
            {"task_id": task.id, "crypto_amount_sent": 0.15, "network_txid": "4c" * 32}
        ).action_record()
        self.env.invalidate_all()
        self.assertEqual(task.state, "done")
        self.assertEqual(review.state, "closed")
        self.assertFalse(
            self.env["payment.transaction"].search([("operation", "=", "refund")])
        )

    @mute_logger(*LOGGERS)
    def test_61_overpaid(self):
        """Test 61 (R88): «Devolver el exceso» on an overpaid review asks BTCPay
        for the overpaid amount."""
        tx, review = self.overpaid()
        self.fake.calls = []
        review.with_user(self.acc).action_btcpay_refund()
        calls = self.fake.refund_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["json"],
            {"refundVariant": "OverpaidAmount", "payoutMethods": ["BTC-CHAIN"]},
        )
        self.assertEqual(review.state, "refunding")
        self.assertIn(
            "RD$ 295.00", " ".join(self.mail_bodies(self.p1, "Reclame su reembolso"))
        )

    @mute_logger(*LOGGERS)
    def test_61_overpaid_monero_excess(self):
        """R88: the excess of an overpaid Monero payment is paid minus due."""
        tx = self.pay(self.f1, self.coin_xmr)
        self.settle(
            tx,
            method="XMR-CHAIN",
            paid="0.25000000",
            additionalStatus="PaidOver",
            paidAmount="2950.00",
        )
        review = self.reviews(tx)
        review.with_user(self.acc).action_btcpay_refund()
        task = review.btcpay_refund_task_ids
        self.assertAlmostEqual(task.crypto_amount_fixed, 0.05, places=12)
        self.assertEqual(task.amount, 590.0)

    @mute_logger(*LOGGERS)
    def test_review_refund_twice(self):
        """R87, R88: a repeated click, or a refund of the accepted part of an
        overpaid payment while its excess is being returned, is refused."""
        tx, review = self.underpaid()
        review.with_user(self.acc).action_btcpay_refund()
        self.fake.calls = []
        with self.assertRaisesRegex(UserError, IN_PROGRESS):
            review.with_user(self.acc).action_btcpay_refund()
        self.assertFalse(self.fake.refund_calls())
        # Closing or crediting a review being refunded is not possible either.
        with self.assertRaises(UserError):
            review.with_user(self.acc).action_credit()
        tx2, overpaid = self.overpaid()
        tx2._post_process()
        overpaid.with_user(self.acc).action_btcpay_refund()
        with self.assertRaisesRegex(UserError, IN_PROGRESS):
            self.refund(tx2)
        self.assertFalse(self.refunds(tx2))

    @mute_logger(*LOGGERS)
    def test_review_refund_while_refund_pending(self):
        """R87 (5): the excess of an overpaid payment is not returned while a
        refund of the payment itself is pending in BTCPay."""
        tx, review = self.overpaid()
        tx._post_process()
        self.env.invalidate_all()
        self.refund(tx, amount=100.0)
        self.fake.calls = []
        with self.assertRaisesRegex(UserError, IN_PROGRESS):
            review.with_user(self.acc).action_btcpay_refund()
        self.assertFalse(self.fake.refund_calls())
        self.assertEqual(review.state, "open")

    @mute_logger(*LOGGERS)
    def test_review_refund_access(self):
        """R89: billing cannot return money from a review."""
        tx, review = self.underpaid()
        with self.assertRaises(AccessError):
            review.with_user(self.billing).action_btcpay_refund()
        self.assertEqual(review.state, "open")

    @mute_logger(*LOGGERS)
    def test_review_refund_btcpay_refused(self):
        """R92: when BTCPay answers 4xx, the review's money is returned by
        hand; the review says so."""
        tx, review = self.underpaid()
        self.fake.failures[("POST", "/refund")] = 422
        review.with_user(self.acc).action_btcpay_refund()
        task = review.btcpay_refund_task_ids
        self.assertEqual(len(task), 1)
        self.assertAlmostEqual(task.crypto_amount_fixed, 0.00025, places=8)
        self.assertEqual(review.state, "refunding")
        self.assertIn(
            "BTCPay no pudo crear el reembolso; se creó un reembolso manual.",
            " ".join(review.message_ids.mapped("body")),
        )

    @mute_logger(*LOGGERS)
    def test_review_task_cancelled(self):
        """R87 (6): cancelling the task of a review opens the review again."""
        tx, review = self.underpaid(
            self.coin_xmr, method="XMR-CHAIN", paid="0.15000000", value="1770.00"
        )
        review.with_user(self.acc).action_btcpay_refund()
        task = review.btcpay_refund_task_ids
        task.with_user(self.acc).note = "El cliente completará el pago"
        task.with_user(self.acc).action_cancel()
        self.assertEqual(task.state, "cancelled")
        self.assertEqual(review.state, "open")
