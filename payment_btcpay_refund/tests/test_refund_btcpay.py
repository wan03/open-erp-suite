# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Refunds of accepted payments that BTCPay pays with a claim link (spec
section 9, R79, R80, R87, R92; acceptance tests 52, 53 and 62), and every way
of paying such a refund twice."""

from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import LOGGERS, BTCPayRefundCommon, plain

IN_PROGRESS = "Ya hay un reembolso en curso para este pago."


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestRefundBTCPay(BTCPayRefundCommon):
    @mute_logger(*LOGGERS)
    def test_52_full_refund(self):
        """Test 52 (R79, R80): a full refund of a Bitcoin payment asks BTCPay
        for a pull payment paid in Bitcoin only, emails the claim link, and is
        done when BTCPay reports the payout completed."""
        t1 = self.t1()
        wizard = self.refund_wizard(t1, user=self.acc)
        self.assertEqual(
            dict(
                wizard._fields["btcpay_refund_route"]._description_selection(
                    wizard.with_context(lang="es_DO").env
                )
            )[wizard.btcpay_refund_route],
            "BTCPay (el cliente reclama con un enlace)",
        )
        self.fake.calls = []
        wizard.action_refund()
        self.env.invalidate_all()
        calls = self.fake.refund_calls()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["url"].endswith("/invoices/INV1/refund"))
        self.assertEqual(
            calls[0]["json"], {"refundVariant": "Fiat", "payoutMethods": ["BTC-CHAIN"]}
        )
        self.assertFalse(self.fake.unexpected)
        refund = self.refunds(t1)
        self.assertEqual(len(refund), 1)
        self.assertEqual(refund.state, "pending")
        self.assertEqual(refund.provider_reference, "PP1")
        bodies = self.mail_bodies(self.p1, "Reclame su reembolso")
        self.assertEqual(len(bodies), 1)
        self.assertIn("https://btcpay.ejemplo.test/pull-payments/PP1", bodies[0])
        self.assertIn(
            "Abra el enlace e indique una dirección de Bitcoin o una factura Lightning",
            bodies[0],
        )
        self.assertIn("RD$ 2,360.00", bodies[0])
        self.payout_webhook("PP1", "Completed")
        self.assertEqual(refund.state, "done")

    @mute_logger(*LOGGERS)
    def test_53_partial_lightning(self):
        """Test 53 (R80): a partial refund of a Lightning payment is a custom
        amount in the document currency, paid over Lightning."""
        tx = self.done_tx(self.f1, self.coin_ln, "BTC-LN", "0.00040000")
        self.fake.calls = []
        self.refund(tx, amount=1000.0)
        calls = self.fake.refund_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["json"],
            {
                "refundVariant": "Custom",
                "customAmount": "1000.0",
                "customCurrency": "DOP",
                "payoutMethods": ["BTC-LN"],
            },
        )
        self.assertEqual(self.refunds(tx).state, "pending")

    @mute_logger(*LOGGERS)
    def test_62_btcpay_cannot_send(self):
        """Test 62 (R92): BTCPay refuses the refund with HTTP 422, so a refund
        sent by hand is created instead and the refund transaction says so."""
        t1 = self.t1()
        self.fake.failures[("POST", "/refund")] = 422
        self.refund(t1)
        refund = self.refunds(t1)
        self.assertEqual(refund.state, "pending")
        self.assertEqual(
            refund.state_message,
            "BTCPay no pudo crear el reembolso; se creó un reembolso manual.",
        )
        task = self.tasks(t1)
        self.assertEqual(len(task), 1)
        self.assertEqual(task.refund_transaction_id, refund)
        self.assertEqual(task.payment_method_id, self.coin_btc)
        self.assertEqual(task.state, "waiting_address")
        self.assertEqual(task.amount, 2360.0)

    @mute_logger(*LOGGERS)
    def test_62b_btcpay_unreachable(self):
        """R92: an HTTP 5xx answer is shown as the base does, and neither a
        pull payment nor a task is created."""
        t1 = self.t1()
        self.fake.failures[("POST", "/refund")] = 500
        self.refund(t1)
        refund = self.refunds(t1)
        self.assertEqual(refund.state, "error")
        self.assertFalse(refund.provider_reference)
        self.assertFalse(self.tasks(t1))
        self.assertFalse(self.mails_to(self.p1, "Reclame su reembolso"))
        # Nothing is in progress: the refund can be asked again.
        del self.fake.failures[("POST", "/refund")]
        self.refund(t1)
        self.assertEqual(self.refunds(t1)[-1].state, "pending")

    # === paying twice === #

    @mute_logger(*LOGGERS)
    def test_repeated_click(self):
        """R87 (5): a second refund request while BTCPay's refund is pending is
        refused before anything is created or sent to BTCPay."""
        t1 = self.t1()
        self.refund(t1, amount=1000.0)
        self.fake.calls = []
        with self.assertRaisesRegex(UserError, IN_PROGRESS):
            self.refund(t1, amount=1000.0)
        self.assertFalse(self.fake.refund_calls())
        self.assertEqual(len(self.refunds(t1)), 1)

    @mute_logger(*LOGGERS)
    def test_two_people_at_once(self):
        """R87 (5): the refund locks the paid transaction before it looks for a
        refund in progress, so of two people refunding at the same moment the
        second waits for the first and then finds its refund."""
        t1 = self.t1()
        cr = self.env.cr
        queries = []
        execute = cr.execute

        def spy(query, params=None, log_exceptions=True):
            queries.append(getattr(query, "code", None) or str(query))
            return execute(query, params, log_exceptions)

        with patch.object(cr, "execute", spy):
            self.refund(t1)
        lock = next(
            (
                i
                for i, q in enumerate(queries)
                if "FOR UPDATE" in q and "payment_transaction" in q
            ),
            None,
        )
        self.assertIsNotNone(lock, "the paid transaction is locked")
        first_refund_insert = next(
            i
            for i, q in enumerate(queries)
            if q.startswith('INSERT INTO "payment_transaction"')
        )
        self.assertLess(lock, first_refund_insert)

    @mute_logger(*LOGGERS)
    def test_manual_refund_while_btcpay_pending(self):
        """R87 (5): while BTCPay's refund is pending (even after BTCPay
        cancelled one payout: the claim link stays valid), no other refund of
        the payment, by hand or by BTCPay, can start."""
        t1 = self.t1()
        self.refund(t1)
        self.payout_webhook("PP1", "Cancelled")
        refund = self.refunds(t1)
        self.assertEqual(refund.state, "pending")
        self.fake.failures[("POST", "/refund")] = 422  # would fall back to a task
        with self.assertRaisesRegex(UserError, IN_PROGRESS):
            self.refund(t1)
        self.assertFalse(self.tasks(t1))

    @mute_logger(*LOGGERS)
    def test_payout_cancelled_activity(self):
        """R80: a payout cancelled in BTCPay gives the review responsible an
        activity, once."""
        t1 = self.t1()
        self.refund(t1)
        refund = self.refunds(t1)
        self.payout_webhook("PP1", "Cancelled")
        self.payout_webhook("PP1", "Cancelled")
        activities = self.env["mail.activity"].search(
            [
                (
                    "summary",
                    "=",
                    f"El reembolso {refund.reference} fue cancelado en BTCPay",
                )
            ]
        )
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities.user_id, self.acc)

    @mute_logger(*LOGGERS)
    def test_webhook_twice_and_late(self):
        """R63, R87: a payout webhook that arrives twice, or a late one, books
        the refund once and changes nothing after it."""
        t1 = self.t1()
        self.refund(t1)
        refund = self.refunds(t1)
        self.payout_webhook("PP1", "Completed")
        self.payout_webhook("PP1", "Completed", delivery="P1")  # same delivery
        self.payout_webhook("PP1", "Completed")  # a new delivery
        self.payout_webhook("PP1", "Cancelled")  # late
        self.assertEqual(refund.state, "done")
        refund._post_process()
        self.env.invalidate_all()
        payments = self.env["account.payment"].search(
            [("payment_transaction_id", "=", refund.id)]
        )
        self.assertEqual(len(payments), 1)
        self.assertEqual(payments.amount, 2360.0)
        self.assertFalse(
            self.env["mail.activity"].search([("summary", "ilike", refund.reference)])
        )
        # A late invoice webhook of the paid invoice starts no refund.
        self.fake.calls = []
        self.W("InvoiceSettled", "INV1")
        self.assertFalse(self.fake.refund_calls())
        self.assertEqual(len(self.refunds(t1)), 1)
        self.assertEqual(t1.state, "done")

    @mute_logger(*LOGGERS)
    def test_wizard_route_manual(self):
        """R79: the refund wizard of a Monero payment shows the manual route."""
        t2 = self.t2()
        wizard = self.refund_wizard(t2, user=self.acc)
        self.assertEqual(wizard.btcpay_refund_route, "manual")
        self.assertEqual(
            plain(
                dict(
                    wizard._fields["btcpay_refund_route"]._description_selection(
                        wizard.with_context(lang="es_DO").env
                    )
                )["manual"]
            ),
            "A mano desde la billetera del negocio",
        )
