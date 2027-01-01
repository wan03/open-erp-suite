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

    # === Closing by hand a refund nobody claims (issue #288, question 3) === #

    @mute_logger(*LOGGERS)
    def test_close_unclaimed_refund_by_hand(self):
        """R88, as answered on issue #288 (question 3): a billing administrator
        closes by hand, with a note, a review whose claim link was never paid;
        the button warns first that the link may still pay. The refund is then
        no longer in progress."""
        tx, review = self.underpaid()
        review.with_user(self.acc).action_btcpay_refund()
        self.assertEqual(review.state, "refunding")
        with self.assertRaises(AccessError):
            review.with_user(self.billing).action_btcpay_close_refund()
        with self.assertRaisesRegex(
            UserError, "Escriba una nota antes de cerrar la revisión."
        ):
            review.with_user(self.acc).action_btcpay_close_refund()
        self.assertEqual(review.state, "refunding")
        review.with_user(self.acc).note = "El cliente no reclamó el enlace"
        review.with_user(self.acc).action_btcpay_close_refund()
        self.env.invalidate_all()
        self.assertEqual(review.state, "closed")
        self.assertEqual(review.decided_by_id, self.acc)
        self.assertIn(
            "El cliente no reclamó el enlace",
            " ".join(review.message_ids.mapped("body")),
        )
        self.assertFalse(tx._btcpay_refund_in_progress())
        arch = (
            self.env["payment.btcpay.review"]
            .with_context(lang="es_DO")
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("Cerrar a mano", arch)
        self.assertIn(
            "El enlace de reclamo del cliente sigue vigente en BTCPay y todavía "
            "puede pagar este reembolso.",
            arch,
        )

    @mute_logger(*LOGGERS)
    def test_close_refund_refused_while_payout_in_progress(self):
        """Issue #288 (question 3): never while BTCPay says a payout of the
        refund is in progress; once BTCPay cancels it, the review can be
        closed."""
        tx, review = self.underpaid()
        review.with_user(self.acc).action_btcpay_refund()
        review.with_user(self.acc).note = "El cliente no reclamó el enlace"
        for event, state in (
            ("PayoutCreated", "AwaitingApproval"),
            ("PayoutApproved", "AwaitingPayment"),
            ("PayoutUpdated", "InProgress"),
        ):
            self.payout_webhook("PP1", state, event=event, payout="PO-A")
            self.assertTrue(review.btcpay_payout_in_progress, state)
            with self.assertRaisesRegex(UserError, "BTCPay informa de un pago"):
                review.with_user(self.acc).action_btcpay_close_refund()
            self.assertEqual(review.state, "refunding")
        self.payout_webhook("PP1", "Cancelled", payout="PO-A")
        self.assertFalse(review.btcpay_payout_in_progress)
        # A second payout of the same claim link is still being paid.
        self.payout_webhook("PP1", "AwaitingApproval", payout="PO-B")
        with self.assertRaisesRegex(UserError, "BTCPay informa de un pago"):
            review.with_user(self.acc).action_btcpay_close_refund()
        self.payout_webhook("PP1", "Cancelled", payout="PO-B")
        review.with_user(self.acc).action_btcpay_close_refund()
        self.assertEqual(review.state, "closed")

    @mute_logger(*LOGGERS)
    def test_closed_refund_paid_later(self):
        """Issue #288 (question 3): if the claim link pays after the review was
        closed by hand, the review says so and the review responsible gets
        an activity."""
        tx, review = self.underpaid()
        review.with_user(self.acc).action_btcpay_refund()
        review.with_user(self.acc).note = "El cliente no reclamó el enlace"
        review.with_user(self.acc).action_btcpay_close_refund()
        self.payout_webhook("PP1", "Completed", payout="PO-C")
        self.env.invalidate_all()
        self.assertEqual(review.state, "closed")
        summary = (
            f"BTCPay pagó el reembolso {review.name} después de que la revisión se "
            "cerró a mano"
        )
        self.assertEqual(review.activity_ids.mapped("summary").count(summary), 1)
        # Again, or later: one activity only.
        self.payout_webhook("PP1", "Completed", payout="PO-C")
        self.assertEqual(review.activity_ids.mapped("summary").count(summary), 1)

    @mute_logger(*LOGGERS)
    def test_close_by_hand_only_for_claim_links(self):
        """Issue #288 (question 3): a review whose money is returned by a task
        is not closed by hand: its task is cancelled instead (R87 6)."""
        tx, review = self.underpaid(
            self.coin_xmr, method="XMR-CHAIN", paid="0.15000000", value="1770.00"
        )
        review.with_user(self.acc).action_btcpay_refund()
        review.with_user(self.acc).note = "Cerrar"
        with self.assertRaisesRegex(
            UserError, "Solo se puede cerrar a mano una revisión"
        ):
            review.with_user(self.acc).action_btcpay_close_refund()
        self.assertEqual(review.state, "refunding")
        open_review = self.underpaid()[1]
        open_review.with_user(self.acc).note = "Cerrar"
        with self.assertRaisesRegex(
            UserError, "Solo se puede cerrar a mano una revisión"
        ):
            open_review.with_user(self.acc).action_btcpay_close_refund()
