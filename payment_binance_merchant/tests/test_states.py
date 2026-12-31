# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import timedelta
from unittest.mock import patch

import requests

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from ..utils import loads
from .common import BinanceCommon, fail, ok

QUERY = "/binancepay/openapi/v2/order/query"
CLOSE = "/binancepay/openapi/order/close"


@tagged("post_install", "-at_install")
class TestStates(BinanceCommon):
    def setUp(self):
        super().setUp()
        self.quiet()

    def notify(self, tx, status="PAY_SUCCESS", **changes):
        self.env["payment.transaction"]._binance_handle_notification(
            self.webhook_payload(tx, status, **changes)
        )

    def test_11_amount_mismatch(self):
        """Test 11 (R61, M14): a totalFee of 19.00000000 puts the transaction in
        error naming both amounts; so does currency USDC."""
        tx = self.pay()
        self.notify(tx, **{'\\"totalFee\\":19.18699187': '\\"totalFee\\":19.00000000'})
        self.assertEqual(tx.state, "error")
        self.assertEqual(
            tx.state_message,
            "The amount or currency confirmed by Binance does not match: expected "
            "19.18699187 USDT, received 19.00000000 USDT.",
        )
        tx = self.pay("S00042-1")
        self.notify(
            tx,
            **{
                '\\"currency\\":\\"USDT\\",\\"transactionId': (
                    '\\"currency\\":\\"USDC\\",\\"transactionId'
                )
            },
        )
        self.assertEqual(tx.state, "error")
        self.assertIn("19.18699187 USDC", tx.state_message)

    def test_61_crypto_document_amount(self):
        """R61: for a crypto-priced document the order amount must also equal the
        transaction amount."""
        btc = self.env["res.currency"].create(
            {"name": "BTC", "symbol": "BTC", "rounding": 0.000001, "active": True}
        )
        self.fake.set(
            "/binancepay/openapi/v3/order",
            self.create_order_answer(
                currency="BTC", fiatCurrency=None, fiatAmount=None
            ),
        )
        tx = self.pay("S00051", amount=19.0, currency=btc)
        self.assertEqual(tx.state, "pending")
        # Binance confirms its own order amount and currency, which is not the
        # document's amount.
        self.notify(
            tx,
            **{
                '\\"currency\\":\\"USDT\\",\\"transactionId': (
                    '\\"currency\\":\\"BTC\\",\\"transactionId'
                )
            },
        )
        self.assertEqual(tx.state, "error")
        self.assertIn("expected 19.00000000 BTC", tx.state_message)
        self.assertIn("received 19.18699187 BTC", tx.state_message)

    def test_13_closed_and_mapping(self):
        """Test 13 and R60: PAY_CLOSED cancels with M11; EXPIRED with M12; ERROR
        and PAY_FAIL give error with M13; INITIAL and PENDING keep pending; an
        unknown status changes nothing."""
        tx = self.pay("A1")
        self.notify(tx, "PAY_CLOSED")
        self.assertEqual(
            (tx.state, tx.state_message), ("cancel", "The order was closed in Binance.")
        )
        # R63: a second PAY_CLOSED changes nothing.
        self.notify(tx, "PAY_CLOSED")
        self.assertEqual(tx.state, "cancel")

        tx = self.pay("A2")
        self.fake.set(QUERY, self.query_answer(tx, "EXPIRED"))
        tx.action_binance_query()
        self.assertEqual(
            (tx.state, tx.state_message),
            ("cancel", "The order expired in Binance without being paid."),
        )

        for status, reference in (("ERROR", "A3"), ("PAY_FAIL", "A4")):
            tx = self.pay(reference)
            if status == "ERROR":
                self.fake.set(QUERY, self.query_answer(tx, status))
                tx.action_binance_query()
            else:
                self.notify(tx, status)
            self.assertEqual(
                (tx.state, tx.state_message),
                ("error", "Binance reported an error on this order."),
            )

        for status in ("INITIAL", "PENDING", "SOMETHING_NEW"):
            tx = self.pay(f"A5{status}")
            self.fake.set(QUERY, self.query_answer(tx, status))
            tx.action_binance_query()
            self.assertEqual(tx.state, "pending")
            self.assertEqual(tx.binance_last_query_result, status)
            self.assertTrue(tx.binance_last_query_at)

    def test_60_refund_statuses_mean_paid(self):
        """R60: a query answering REFUNDING, REFUNDED or FULL_REFUNDED makes a
        pending transaction done."""
        for status in ("REFUNDING", "REFUNDED", "FULL_REFUNDED", "PAID"):
            tx = self.pay(f"B{status}")
            self.fake.set(QUERY, self.query_answer(tx, status))
            tx.action_binance_query()
            self.assertEqual(tx.state, "done", status)

    def test_57_no_prepay_id(self):
        """R57: a payment webhook that names no prepay id changes nothing."""
        tx = self.pay()
        payload = self.webhook_payload(tx)
        payload.pop("bizIdStr")
        payload.pop("bizId")
        self.env["payment.transaction"]._binance_handle_notification(payload)
        self.assertEqual(tx.state, "pending")

    def test_56_parsing(self):
        """R56: ``data`` as an object and the prepay id from ``bizId`` alone are
        accepted; amounts are exact decimals."""
        tx = self.pay()
        payload = self.webhook_payload(tx)
        payload["data"] = loads(payload["data"])
        payload.pop("bizIdStr")
        self.assertEqual(str(payload["bizId"]), "390000000000000017")
        self.env["payment.transaction"]._binance_handle_notification(payload)
        self.assertEqual(tx.state, "done")
        self.assertAlmostEqual(tx.binance_commission, 0.19186992, places=8)

    def test_14_closed_after_paid(self):
        """Test 14 (R64): a done transaction that gets PAY_CLOSED stays done."""
        tx = self.make_paid_tx()
        self.notify(tx, "PAY_CLOSED")
        self.assertEqual(tx.state, "done")
        self.fake.set(QUERY, self.query_answer(tx, "CANCELED"))
        tx._binance_query()
        self.assertEqual(tx.state, "done")

    def test_15_paid_after_cancel(self):
        """Test 15 (R64, M15): a transaction cancelled by an EXPIRED query gets
        PAY_SUCCESS; the confirming query answers PAID with matching amounts, so
        it becomes done with M15. If the query answers EXPIRED, it stays
        cancelled."""
        tx = self.pay()
        self.fake.set(QUERY, self.query_answer(tx, "EXPIRED"))
        tx._binance_query()
        self.assertEqual(tx.state, "cancel")
        self.notify(tx)
        self.assertEqual(tx.state, "cancel")
        self.assertEqual(len(self.fake.calls_to(QUERY)), 2)

        self.fake.set(QUERY, self.query_answer(tx, "PAID"))
        with patch.object(
            self.registry["payment.transaction"], "_log_message_on_linked_documents"
        ) as log:
            self.notify(tx)
        self.assertEqual(tx.state, "done")
        self.assertEqual(
            tx.state_message,
            "Binance confirmed a payment for an order that had been closed. Check "
            "whether the customer paid twice.",
        )
        self.assertIn(
            tx.state_message, [str(call.args[0]) for call in log.call_args_list]
        )

    def test_15_paid_after_cancel_mismatch(self):
        """R64: if the confirming query's amount does not match, the cancelled
        transaction is not marked done."""
        tx = self.pay()
        self.notify(tx, "PAY_CLOSED")
        self.fake.set(QUERY, self.query_answer(tx, "PAID", amount="1.00000000"))
        self.notify(tx)
        self.assertNotEqual(tx.state, "done")

    def test_21_scheduled_query(self):
        """Test 21 (R65, M12, M16): three pending transactions 10 minutes old get
        EXPIRED, INITIAL and a timeout: cancelled, pending, pending with the
        error stored. One 8 days past its expiry, still INITIAL, goes to error
        with M16."""
        expired, initial, timeout = self.pay("C1"), self.pay("C2"), self.pay("C3")
        late = self.pay("C4")
        late.binance_expire_at = fields.Datetime.now() - timedelta(days=8)
        young = self.pay("C5")
        self.age(expired | initial | timeout | late, minutes=10)
        answers = {
            expired.binance_trade_no: self.query_answer(expired, "EXPIRED"),
            initial.binance_trade_no: self.query_answer(initial, "INITIAL"),
            timeout.binance_trade_no: requests.exceptions.Timeout(),
            late.binance_trade_no: self.query_answer(late, "INITIAL"),
        }
        self.fake.set(QUERY, lambda body: answers[body["merchantTradeNo"]])
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ) as commit:
            self.env["payment.transaction"]._cron_binance_query_pending()
        self.assertEqual(expired.state, "cancel")
        self.assertEqual(
            expired.state_message, "The order expired in Binance without being paid."
        )
        self.assertEqual(initial.state, "pending")
        self.assertEqual(timeout.state, "pending")
        self.assertEqual(
            timeout.binance_last_query_result,
            "Binance could not be reached. Try again in a few minutes.",
        )
        self.assertEqual(late.state, "error")
        self.assertEqual(
            late.state_message,
            "Binance has not confirmed the final status of this order. Check it in "
            "Binance.",
        )
        self.assertEqual(young.state, "pending")
        self.assertFalse(young.binance_last_query_at)
        self.assertEqual(commit.call_count, 4)

        # R65: queried less than 5 minutes ago, so not queried again.
        calls = len(self.fake.calls_to(QUERY))
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ):
            self.env["payment.transaction"]._cron_binance_query_pending()
        self.assertEqual(len(self.fake.calls_to(QUERY)), calls)

    def test_65_long_expired_once_a_day(self):
        """R65: an order whose expiry passed more than 25 hours ago is queried at
        most once a day."""
        tx = self.pay("D1")
        self.age(tx, minutes=10)
        tx.write(
            {
                "binance_expire_at": fields.Datetime.now() - timedelta(hours=30),
                "binance_last_query_at": fields.Datetime.now() - timedelta(hours=2),
            }
        )
        self.fake.set(QUERY, self.query_answer(tx, "INITIAL"))
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ):
            self.env["payment.transaction"]._cron_binance_query_pending()
        self.assertFalse(self.fake.calls_to(QUERY))
        tx.binance_last_query_at = fields.Datetime.now() - timedelta(hours=25)
        with patch.object(
            self.registry["ir.cron"], "_commit_progress", return_value=100.0
        ):
            self.env["payment.transaction"]._cron_binance_query_pending()
        self.assertEqual(len(self.fake.calls_to(QUERY)), 1)

    def test_65_stops_on_rate_limit(self):
        """R65: HTTP 429 or 5xx stops the run."""
        first, second = self.pay("E1"), self.pay("E2")
        self.age(first | second, minutes=10)
        for status in (429, 503):
            self.fake.calls.clear()
            first.binance_last_query_at = second.binance_last_query_at = False
            self.fake.set(QUERY, (status, "busy"))
            with patch.object(
                self.registry["ir.cron"], "_commit_progress", return_value=100.0
            ):
                self.env["payment.transaction"]._cron_binance_query_pending()
            self.assertEqual(len(self.fake.calls_to(QUERY)), 1)
            self.assertEqual(first.state, "pending")

    def test_66_buttons(self):
        """R66, R62: "Query Binance" queries now; "Close in Binance" sends Close
        Order and shows the answer. Both need rights on the transaction."""
        tx = self.pay()
        self.fake.set(QUERY, self.query_answer(tx, "INITIAL"))
        tx.action_binance_query()
        call = self.fake.calls_to(QUERY)[-1]
        self.assertEqual(call["json"], {"merchantTradeNo": tx.binance_trade_no})
        action = tx.action_binance_close()
        self.assertEqual(action["params"]["type"], "success")
        self.assertEqual(
            self.fake.calls_to(CLOSE)[-1]["json"],
            {"merchantTradeNo": tx.binance_trade_no},
        )
        self.assertEqual(tx.state, "pending")
        self.fake.set(CLOSE, fail("400204"))
        action = tx.action_binance_close()
        self.assertEqual(action["params"]["type"], "danger")
        self.assertIn("already paid", action["params"]["message"])
        user = self._create_new_internal_user(login="binance_no_rights")
        with self.assertRaises(AccessError):
            tx.with_user(user).action_binance_query()

    def test_62_query_errors_stored(self):
        """R62: a failed query stores its error text and changes nothing."""
        tx = self.pay()
        self.fake.set(QUERY, fail("400202"))
        tx.action_binance_query()
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.binance_last_query_result, "Binance cannot find the order.")
        self.assertEqual(ok(True)[0], 200)


@tagged("post_install", "-at_install")
class TestReturnRoute(BinanceCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self.quiet()

    def test_20_return(self):
        """Test 20 (R40): the return queries a pending order, the transaction is
        done and the browser goes to /payment/status; a second return within 10
        seconds makes no query; an unknown ref goes to /payment/status too."""
        tx = self.pay()
        self.fake.set(QUERY, self.query_answer(tx, "PAID"))
        route = f"/payment/binance_merchant/return?ref={tx.binance_trade_no}"
        response = self.url_open(route, allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))
        self.env.invalidate_all()
        self.assertEqual(tx.state, "done")
        self.assertEqual(len(self.fake.calls_to(QUERY)), 1)

        other = self.pay("S00045")
        self.fake.set(QUERY, self.query_answer(other, "INITIAL"))
        route = f"/payment/binance_merchant/return?ref={other.binance_trade_no}"
        self.url_open(route, allow_redirects=False)
        response = self.url_open(route, allow_redirects=False)
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))
        self.assertEqual(len(self.fake.calls_to(QUERY)), 2)

        for ref in ("OES1NOEXISTEZ1", "", "x' OR 1=1 --"):
            response = self.url_open(
                f"/payment/binance_merchant/return?ref={ref}", allow_redirects=False
            )
            self.assertEqual(response.status_code, 303)
            self.assertTrue(response.headers["Location"].endswith("/payment/status"))
        response = self.url_open(
            "/payment/binance_merchant/return", allow_redirects=False
        )
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))
        self.assertEqual(len(self.fake.calls_to(QUERY)), 2)

    def test_40_return_cannot_force_a_state(self):
        """R40: the return carries no status; whatever its parameters say, only
        the query decides."""
        tx = self.pay()
        self.fake.set(QUERY, self.query_answer(tx, "INITIAL"))
        self.url_open(
            f"/payment/binance_merchant/return?ref={tx.binance_trade_no}"
            "&status=PAID&bizStatus=PAY_SUCCESS",
            allow_redirects=False,
        )
        self.env.invalidate_all()
        self.assertEqual(tx.state, "pending")
