# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json

from cryptography.hazmat.primitives.asymmetric import rsa

from odoo.tests import HttpCase, tagged

from .common import APPENDIX_B_PEM, SERIAL, W1, W2, W3, BinanceCommon, ok

ROUTE = "/payment/binance_merchant/webhook"
CERTS_NEW = "/binancepay/openapi/certificates-new"
CERTS_OLD = "/binancepay/openapi/certificates"
QUERY = "/binancepay/openapi/v2/order/query"
REFUND = "/binancepay/openapi/order/refund"
SUCCESS = b'{"returnCode":"SUCCESS","returnMessage":null}'


@tagged("post_install", "-at_install")
class TestWebhookRoute(BinanceCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self.quiet()

    def post(self, body, headers):
        response = self.url_open(
            ROUTE,
            data=body.encode() if isinstance(body, str) else body,
            headers=headers,
        )
        self.env.invalidate_all()
        return response

    def assertFail(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        answer = json.loads(response.content)
        self.assertEqual(answer["returnCode"], "FAIL")
        self.assertTrue(answer["returnMessage"])

    def assertSuccess(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertEqual(response.content, SUCCESS)

    def test_03_lower_case_headers(self):
        """Test 3 (R51, R52): W1 with its signature under lower-case header names
        is accepted (unknown order, SUCCESS); one changed byte gives FAIL."""
        self.set_store(new={SERIAL: APPENDIX_B_PEM}, refreshed_ago=10)
        timestamp, nonce, body, signature = W1
        headers = {
            "content-type": "application/json",
            "binancepay-timestamp": timestamp,
            "binancepay-nonce": nonce,
            "binancepay-signature-new": signature,
            "binancepay-certificate-sn-new": SERIAL,
        }
        self.assertSuccess(self.post(body, headers))
        changed = body.replace("19.18699187", "19.18699188", 1)
        self.assertFail(self.post(changed, headers))
        self.assertFalse(self.fake.calls)

    def test_10_paid(self):
        """Test 10 (R50-R57, R60, R61): a W1-shaped PAY_SUCCESS signed with the
        test key makes the transaction done with Binance's data."""
        tx = self.pay()
        body = self.webhook_body(tx)
        response = self.post(body, self.webhook_headers(body))
        self.assertSuccess(response)
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.binance_transaction_id, "M_P_900000000000000001")
        self.assertAlmostEqual(tx.binance_commission, 0.19186992, places=8)
        self.assertEqual(
            tx.binance_paid_with,
            [{"coin": "USDT", "amount": "19.18699187", "price": "1"}],
        )
        self.assertAlmostEqual(tx.binance_implied_rate, 61.5, places=8)
        self.assertEqual(tx.binance_pay_method, "funding")
        self.assertEqual(tx.binance_status, "PAY_SUCCESS")
        self.assertTrue(tx.binance_transact_time)

        # Test 12 (R63): the same webhook again changes nothing.
        last_change = tx.last_state_change
        self.assertSuccess(self.post(body, self.webhook_headers(body)))
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.last_state_change, last_change)

    def test_16_unknown_order(self):
        """Test 16 (R55, R57): a valid PAY_SUCCESS for OES1NOEXISTEZ1 gets SUCCESS
        and changes nothing."""
        tx = self.pay()
        body = self.webhook_body().replace("OES1S00042Z17", "OES1NOEXISTEZ1")
        with self.assertLogs(
            "odoo.addons.payment_binance_merchant.models.payment_transaction",
            "WARNING",
        ) as logs:
            self.assertSuccess(self.post(body, self.webhook_headers(body)))
        self.assertIn("OES1NOEXISTEZ1", logs.output[0])
        self.assertEqual(tx.state, "pending")

    def test_17_bad_signature(self):
        """Test 17 (R52, R55): W1 signed with another key gets FAIL; the
        transaction is unchanged. So are a missing signature, a missing
        timestamp or nonce, half of the new headers, and a body that is not
        JSON."""
        tx = self.pay()
        body = self.webhook_body(tx)
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        bad = self.sign(body, key=other_key)
        self.assertFail(self.post(body, self.webhook_headers(body, signature=bad)))
        headers = self.webhook_headers(body)
        for missing in (
            "BinancePay-Signature-New",
            "BinancePay-Timestamp",
            "BinancePay-Nonce",
        ):
            partial = dict(headers)
            del partial[missing]
            self.assertFail(self.post(body, partial))
        # The signature covers the timestamp and the nonce.
        changed = dict(headers, **{"BinancePay-Timestamp": "1798700300001"})
        self.assertFail(self.post(body, changed))
        self.assertFail(self.post("not json", self.webhook_headers("not json")))
        self.assertFail(self.post("[1]", self.webhook_headers("[1]")))
        self.assertEqual(tx.state, "pending")

    def test_17_tampered_amount_and_order(self):
        """R52: changing the amount, the currency or the order of a signed
        webhook breaks the signature."""
        tx = self.pay()
        other = self.pay("S00099")
        body = self.webhook_body(tx)
        headers = self.webhook_headers(body)
        for tampered in (
            body.replace("19.18699187", "1.00000000"),
            body.replace("USDT", "BUSD"),
            body.replace(tx.binance_trade_no, other.binance_trade_no),
        ):
            self.assertFail(self.post(tampered, headers))
        self.assertEqual(tx.state, "pending")
        self.assertEqual(other.state, "pending")

    def test_18_unknown_serial_recent_refresh(self):
        """Test 18 (R53): an unknown serial with the store refreshed 30 seconds
        ago gets FAIL and makes no certificate call."""
        tx = self.pay()
        self.set_store(new={SERIAL: self.webhook_pem}, refreshed_ago=30)
        body = self.webhook_body(tx)
        response = self.post(body, self.webhook_headers(body, serial="F" * 32))
        self.assertFail(response)
        self.assertFalse(self.fake.calls_to(CERTS_NEW))
        self.assertEqual(tx.state, "pending")

    def test_18_unknown_serial_old_refresh(self):
        """Test 18 (R53): with the store refreshed 2 hours ago, exactly one call
        to certificates-new is made; its answer has the serial, and the webhook
        is processed."""
        tx = self.pay()
        self.set_store(new={SERIAL: self.webhook_pem}, refreshed_ago=7200)
        self.fake.set(
            CERTS_NEW, ok([{"certSerial": "F" * 32, "certPublic": self.webhook_pem}])
        )
        body = self.webhook_body(tx)
        response = self.post(body, self.webhook_headers(body, serial="F" * 32))
        self.assertSuccess(response)
        self.assertEqual(len(self.fake.calls_to(CERTS_NEW)), 1)
        self.assertEqual(tx.state, "done")
        self.assertIn("F" * 32, self.binance.sudo().binance_cert_new)

    def test_18_refresh_without_the_serial(self):
        """R53: a refresh that does not bring the serial rejects the webhook, and
        the next webhook within a minute makes no call."""
        tx = self.pay()
        self.set_store(new={SERIAL: self.webhook_pem}, refreshed_ago=7200)
        self.fake.set(
            CERTS_NEW, ok([{"certSerial": SERIAL, "certPublic": self.webhook_pem}])
        )
        body = self.webhook_body(tx)
        headers = self.webhook_headers(body, serial="E" * 32)
        self.assertFail(self.post(body, headers))
        self.assertFail(self.post(body, headers))
        self.assertEqual(len(self.fake.calls_to(CERTS_NEW)), 1)

    def test_19_new_certificate_on(self):
        """Test 19 (R52): when the store holds a new certificate, a webhook with
        only the old headers gets FAIL."""
        tx = self.pay()
        body = self.webhook_body(tx)
        self.set_store(
            new={SERIAL: self.webhook_pem},
            old={"OLD1": self.webhook_pem},
            refreshed_ago=10,
        )
        response = self.post(body, self.webhook_headers(body, serial="OLD1", old=True))
        self.assertFail(response)
        self.assertEqual(tx.state, "pending")

    def test_52_old_certificate(self):
        """R52: with no new certificate yet, the old signature is checked with
        the old certificate of the same serial."""
        tx = self.pay()
        body = self.webhook_body(tx)
        self.set_store(old={"OLD1": self.webhook_pem}, refreshed_ago=10)
        response = self.post(body, self.webhook_headers(body, serial="OLD1", old=True))
        self.assertSuccess(response)
        self.assertEqual(tx.state, "done")

    def test_52_no_fallback_to_old(self):
        """R52: if the new signature fails, the old one is not tried."""
        tx = self.pay()
        body = self.webhook_body(tx)
        self.set_store(new={SERIAL: self.webhook_pem}, old={"OLD1": self.webhook_pem})
        headers = self.webhook_headers(body, serial="OLD1", old=True)
        headers.update(
            {
                "BinancePay-Signature-New": self.sign(body + " "),
                "BinancePay-Certificate-SN-New": SERIAL,
            }
        )
        self.assertFail(self.post(body, headers))
        self.assertEqual(tx.state, "pending")

    def test_13_closed(self):
        """Test 13 (R60, M11): a W2-shaped PAY_CLOSED cancels a pending
        transaction."""
        tx = self.pay("S00043")
        body = (
            W2[2]
            .replace("OES1S00043Z18", tx.binance_trade_no)
            .replace("390000000000000018", "390000000000000017")
        )
        self.assertSuccess(self.post(body, self.webhook_headers(body)))
        self.assertEqual(tx.state, "cancel")
        self.assertEqual(tx.state_message, "The order was closed in Binance.")

    def test_57_other_prepay_id(self):
        """R57: a signed webhook whose prepay id is not the stored one changes
        nothing and is answered SUCCESS."""
        tx = self.pay()
        body = self.webhook_body(tx).replace(
            '"bizIdStr":"390000000000000017"', '"bizIdStr":"390000000000000099"'
        )
        self.assertSuccess(self.post(body, self.webhook_headers(body)))
        self.assertEqual(tx.state, "pending")

    def test_55_get_not_allowed(self):
        """R50: the route takes POST only."""
        response = self.url_open(ROUTE)
        self.assertNotEqual(response.status_code, 200)
        self.assertFalse(self.fake.calls_to(QUERY))
        self.assertFalse(self.fake.calls_to(CERTS_OLD))

    def test_28_refund_webhook(self):
        """Test 28 (R75) through the route: a signed W3-shaped REFUND_SUCCESS
        makes the pending refund done; the replay and a changed byte change
        nothing, and a refund for another order is ignored."""
        tx = self.make_paid_tx()
        self.fake.set(REFUND, self.refund_answer("PENDING"))
        child = self.refund(tx, 295.0)
        self.assertEqual(child.state, "pending")

        changed = self.refund_body(tx, child).replace("4.79674796", "1.00000000")
        signature = self.sign(self.refund_body(tx, child))
        self.assertFail(self.post(changed, self.webhook_headers(changed, signature)))
        self.assertEqual(child.state, "pending")

        other = self.refund_body(tx, child).replace(
            "390000000000000017", "390000000000000099"
        )
        self.assertSuccess(self.post(other, self.webhook_headers(other)))
        self.assertEqual(child.state, "pending")

        body = self.refund_body(tx, child)
        headers = self.webhook_headers(body)
        self.assertSuccess(self.post(body, headers))
        self.assertEqual(child.state, "done")
        self.assertEqual(tx.binance_remaining_attempts, 9)
        self.assertSuccess(self.post(body, headers))
        self.assertEqual(child.state, "done")

    def test_75_unknown_refund(self):
        """R75: a refund made in Binance's portal (unknown refundRequestId)
        changes nothing and is answered SUCCESS."""
        tx = self.make_paid_tx()
        body = W3[2].replace("OES1S00042Z17", tx.binance_trade_no)
        self.assertSuccess(self.post(body, self.webhook_headers(body)))
        self.assertFalse(tx.child_transaction_ids)
        self.assertEqual(tx.state, "done")
