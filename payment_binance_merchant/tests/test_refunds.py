# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

import requests

from odoo.exceptions import UserError
from odoo.tests import tagged

from ..utils import dumps, loads
from .common import H4, BinanceCommon, fail

REFUND = "/binancepay/openapi/order/refund"
REFUND_QUERY = "/binancepay/openapi/order/refund/query"
M14 = (
    "The amount or currency confirmed by Binance does not match: expected "
    "%s, received %s."
)
M17 = "Binance did not make the refund."
M18 = (
    "Binance will refund the whole remaining amount on the next refund of this "
    "order, so only a full refund is possible."
)
M19 = "This order has no refunds left in Binance."


@tagged("post_install", "-at_install")
class TestRefunds(BinanceCommon):
    def setUp(self):
        super().setUp()
        self.quiet()
        self.fake.set(REFUND, self.refund_answer())

    def notify(self, payload):
        self.env["payment.transaction"]._binance_handle_notification(payload)

    def test_r70_support(self):
        """R70: full and partial refunds, on the provider and the method."""
        self.assertEqual(self.binance.support_refund, "partial")
        self.assertEqual(self.pm_binance.support_refund, "partial")

    def test_27_full_refund(self):
        """Test 27 (R70-R72): the paid 1,180.00 DOP order is refunded in full:
        19.18699187 asked, REFUNDED with 9 attempts left makes the child done."""
        tx = self.make_paid_tx()
        child = self.refund(tx, 1180.0)
        calls = self.fake.calls_to(REFUND)
        self.assertEqual(len(calls), 1)
        self.assertIn(b'"refundAmount":19.18699187,', calls[0]["body"])
        self.assertEqual(child.operation, "refund")
        self.assertEqual(child.amount, -1180.0)
        self.assertEqual(child.state, "done")
        self.assertEqual(child.binance_refund_request_id, f"OES1R{child.id}")
        self.assertEqual(child.binance_refund_id, "41000000000000001")
        self.assertEqual(child.binance_order_currency, "USDT")
        self.assertAlmostEqual(child.binance_order_amount, 19.18699187, places=8)
        self.assertAlmostEqual(child.binance_commission, 0.01, places=8)
        self.assertEqual(tx.binance_remaining_attempts, 9)
        self.assertTrue(tx.binance_remaining_attempts_known)
        self.assertAlmostEqual(tx.binance_refunded_total, 19.18699187, places=8)

    def test_28_partial_refund(self):
        """Test 28 (R71, R75): 295.00 DOP sends the H4 body with the real ids;
        PENDING keeps the child pending; a W3-shaped REFUND_SUCCESS makes it done,
        and a second one changes nothing."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.assertEqual(child.reference, "R-S00042")
        body = self.fake.calls_to(REFUND)[0]["body"].decode()
        self.assertEqual(body, H4[2].replace("OES1R21", f"OES1R{child.id}"))
        self.assertEqual(child.state, "pending")
        self.assertAlmostEqual(child.binance_order_amount, 4.79674796, places=8)

        self.notify(self.refund_payload(tx, child))
        self.assertEqual(child.state, "done")
        self.assertEqual(tx.binance_remaining_attempts, 9)
        self.assertAlmostEqual(tx.binance_refunded_total, 4.79674796, places=8)
        done_at = child.last_state_change
        self.notify(self.refund_payload(tx, child))
        self.assertEqual(child.state, "done")
        self.assertEqual(child.last_state_change, done_at)
        self.assertFalse(child.state_message)

    def test_r71_full_after_partial(self):
        """R71: a full refund after a partial one asks for the order amount less
        what Binance has refunded so far."""
        tx = self.make_paid_tx()
        self.refund(tx, 295.0)
        child = self.refund(tx, 885.0)
        self.assertEqual(child.state, "done")
        bodies = [call["body"] for call in self.fake.calls_to(REFUND)]
        self.assertIn(b'"refundAmount":4.79674796,', bodies[0])
        self.assertIn(b'"refundAmount":14.39024391,', bodies[1])

    def test_r71_full_from_done_children(self):
        """R71: with no refunded total known, the done children's crypto amounts
        are taken off."""
        tx = self.make_paid_tx()
        self.refund(tx, 295.0)
        tx.binance_refunded_total = 0
        self.refund(tx, 885.0)
        bodies = [call["body"] for call in self.fake.calls_to(REFUND)]
        self.assertIn(b'"refundAmount":14.39024391,', bodies[1])

    def test_r71_crypto_priced(self):
        """R71: a document priced in the order crypto refunds its share."""
        btc = self.env["res.currency"].create(
            {"name": "BTC", "symbol": "BTC", "rounding": 0.000001, "active": True}
        )
        self.fake.set(
            "/binancepay/openapi/v3/order",
            self.create_order_answer(
                currency="BTC", totalFee="0.004", fiatCurrency=None, fiatAmount=None
            ),
        )
        tx = self.pay("S00044", amount=0.004, currency=btc)
        tx._binance_handle_notification(
            self.webhook_payload(
                tx,
                **{
                    "19.18699187": "0.00400000",
                    '\\"currency\\":\\"USDT\\"': '\\"currency\\":\\"BTC\\"',
                },
            )
        )
        self.assertEqual(tx.state, "done")
        self.refund(tx, 0.001)
        self.assertIn(
            b'"refundAmount":0.00100000,', self.fake.calls_to(REFUND)[0]["body"]
        )

    def test_29_one_attempt_left(self):
        """Test 29 (R73): with 1 attempt left a partial refund is refused with M18
        and nothing is sent; a full refund is sent."""
        tx = self.make_paid_tx()
        tx._binance_set_remaining_attempts(1)
        with self.assertRaises(UserError) as caught:
            tx.action_refund(amount_to_refund=100.0)
        self.assertEqual(str(caught.exception), M18)
        self.assertFalse(tx.child_transaction_ids)
        self.assertFalse(self.fake.calls_to(REFUND))
        child = self.refund(tx, 1180.0)
        self.assertEqual(child.state, "done")
        self.assertIn(
            b'"refundAmount":19.18699187,', self.fake.calls_to(REFUND)[0]["body"]
        )

    def test_29_no_attempt_left(self):
        """Test 29 (R73): with 0 attempts left every refund is refused with M19."""
        tx = self.make_paid_tx()
        tx._binance_set_remaining_attempts(0)
        for amount in (100.0, 1180.0):
            with self.assertRaises(UserError) as caught:
                tx.action_refund(amount_to_refund=amount)
            self.assertEqual(str(caught.exception), M19)
        self.assertFalse(tx.child_transaction_ids)
        self.assertFalse(self.fake.calls_to(REFUND))

    def test_r73_unknown_attempts(self):
        """R73: before any refund answer no attempt check applies."""
        tx = self.make_paid_tx()
        self.assertFalse(tx.binance_remaining_attempts_known)
        self.assertEqual(self.refund(tx, 100.0).state, "done")

    def test_30_refund_errors(self):
        """Test 30 (R72): FAIL answers 400611 and 400610 put the child in error
        with their messages (Spanish in test 37)."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, fail("400611"))
        child = self.refund(tx, 100.0)
        self.assertEqual(child.state, "error")
        self.assertEqual(
            child.state_message,
            "There is not enough balance in Binance for the refund.",
        )
        self.fake.set(REFUND, fail("400610"))
        child = self.refund(tx, 100.0)
        self.assertEqual(child.state, "error")
        self.assertEqual(
            child.state_message,
            "The refund is over your limit; an administrator must approve it in "
            "Binance.",
        )
        self.assertFalse(tx.binance_remaining_attempts_known)

    def test_r72_not_made(self):
        """R72: CANCELLED or REFUND_FAIL in the answer puts the child in error with
        M17; a duplicate answer counts like the first one."""
        tx = self.make_paid_tx()
        for status in ("CANCELLED", "REFUND_FAIL"):
            self.fake.set(REFUND, self.refund_answer(status))
            child = self.refund(tx, 100.0)
            self.assertEqual(child.state, "error")
            self.assertEqual(child.state_message, M17)
        self.fake.set(REFUND, self.refund_answer("REFUNDED", duplicate="Y"))
        self.assertEqual(self.refund(tx, 100.0).state, "done")

    def test_r72_unreachable(self):
        """Our design: when Binance cannot be reached the refund may still have
        been made, so the child stays pending for the scheduled query."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, requests.exceptions.ConnectTimeout())
        child = self.refund(tx, 100.0)
        self.assertEqual(child.state, "pending")
        self.assertEqual(
            child.state_message,
            "Binance could not be reached. Try again in a few minutes.",
        )

    def test_r75_rejected(self):
        """R75: REFUND_REJECTED puts the child in error with M17."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.notify(self.refund_payload(tx, child, "REFUND_REJECTED"))
        self.assertEqual(child.state, "error")
        self.assertEqual(child.state_message, M17)

    def test_r75_amount_changed(self):
        """R75: a refundAmount other than the stored crypto amount gives M14."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.notify(
            self.refund_payload(
                tx,
                child,
                **{
                    '\\"refundAmount\\":\\"4.79674796\\"': (
                        '\\"refundAmount\\":\\"4.79674797\\"'
                    )
                },
            )
        )
        self.assertEqual(child.state, "error")
        self.assertEqual(
            child.state_message, M14 % ("4.79674796 USDT", "4.79674797 USDT")
        )

    def test_r75_currency_changed(self):
        """R75: a refund confirmed in another currency gives M14."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.notify(
            self.refund_payload(
                tx,
                child,
                **{'\\"currency\\":\\"USDT\\"': '\\"currency\\":\\"USDC\\"'},
            )
        )
        self.assertEqual(child.state, "error")
        self.assertEqual(
            child.state_message, M14 % ("4.79674796 USDT", "4.79674796 USDC")
        )

    def test_r75_unknown_or_foreign(self):
        """R75: an unknown refundRequestId changes nothing; so does a known one
        that names another order's prepay id."""
        tx = self.make_paid_tx()
        # The answer reports 10 attempts left and nothing refunded yet; the W3
        # webhooks below say 9 and 4.79674796, so any use of them would show.
        self.fake.set(REFUND, self.refund_answer("PENDING", attempts=10, refunded="0"))
        child = self.refund(tx, 295.0)
        self.assertEqual(tx.binance_remaining_attempts, 10)
        self.notify(
            self.refund_payload(
                tx, child, **{child.binance_refund_request_id: "OES1R999999"}
            )
        )
        self.assertEqual(child.state, "pending")
        self.notify(
            self.refund_payload(
                tx, child, **{"390000000000000017": "390000000000000099"}
            )
        )
        self.assertEqual(child.state, "pending")
        self.assertEqual(tx.binance_remaining_attempts, 10)
        self.assertEqual(tx.binance_refunded_total, 0)

    def test_r75_no_prepay_id(self):
        """R57, R75: a refund webhook that names no prepay id at all changes
        nothing."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        payload = self.refund_payload(tx, child)
        payload.pop("bizIdStr")
        payload.pop("bizId")
        payload["data"] = payload["data"].replace(
            '"prepayId":"390000000000000017",', ""
        )
        self.assertNotIn("390000000000000017", payload["data"])
        self.notify(payload)
        self.assertEqual(child.state, "pending")

    def test_56_refund_info_as_string(self):
        """R56: ``refundInfo`` given as a JSON string is read like an object."""

        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        payload = self.refund_payload(tx, child)
        data = loads(payload["data"])
        data["refundInfo"] = dumps(data["refundInfo"])
        payload["data"] = dumps(data)
        self.notify(payload)
        self.assertEqual(child.state, "done")

    def test_r75_payment_webhook_cannot_touch_refund(self):
        """A PAY webhook naming a refund child's request id finds nothing."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.notify(
            self.webhook_payload(
                tx, **{tx.binance_trade_no: child.binance_refund_request_id}
            )
        )
        self.assertEqual(child.state, "pending")

    def test_31_refund_query(self):
        """Test 31 (R76): the scheduled query takes a pending refund child; it
        stays pending on REFUND_PENDING and goes to error (M17) on REFUND_FAIL."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.age(child, minutes=3)
        self.fake.set(REFUND_QUERY, self.refund_answer("REFUND_PENDING"))
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ):
            self.env["payment.transaction"]._cron_binance_query_pending()
        calls = self.fake.calls_to(REFUND_QUERY)
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["body"].decode(),
            f'{{"refundRequestId":"{child.binance_refund_request_id}"}}',
        )
        self.assertEqual(child.state, "pending")
        self.assertTrue(child.binance_last_query_at)

        child.binance_last_query_at = False
        self.fake.set(REFUND_QUERY, self.refund_answer("REFUND_FAIL"))
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ):
            self.env["payment.transaction"]._cron_binance_query_pending()
        self.assertEqual(child.state, "error")
        self.assertEqual(child.state_message, M17)

    def test_r76_query_success(self):
        """R76: REFUND_SUCCESS from Query Refund makes the child done, after the
        same amount check as the webhook; the button queries refunds too."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.fake.set(
            REFUND_QUERY, self.refund_answer("REFUND_SUCCESS", amount="4.79674796")
        )
        child.action_binance_query()
        self.assertEqual(child.state, "done")
        self.assertEqual(len(self.fake.calls_to(REFUND_QUERY)), 1)
