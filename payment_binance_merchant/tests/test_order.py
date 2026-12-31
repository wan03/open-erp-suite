# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json
from datetime import date, datetime
from unittest.mock import patch

import requests

from odoo.tests import tagged

from .. import utils
from .common import (
    API_KEY,
    BASE_URL,
    CHECKOUT_URL,
    H1,
    PREPAY_ID,
    SECRET,
    BinanceCommon,
    fail,
    ok,
)

CREATE = "/binancepay/openapi/v3/order"
CLOSE = "/binancepay/openapi/order/close"


@tagged("post_install", "-at_install")
class TestCreateOrder(BinanceCommon):
    def _patch_sale_order(self, value=True):
        return patch.object(
            self.registry["payment.transaction"],
            "_binance_has_sale_order",
            return_value=value,
        )

    def test_05_create_dop(self):
        """Test 5 (R31-R34): S00042 for 1,180.00 DOP sends H1 (with the real id),
        signed; the transaction is pending with M5 and the Binance data; the
        redirect form is a GET form to the checkout URL."""
        with self._patch_sale_order():
            tx = self.pay("S00042")
        call = self.fake.calls_to(CREATE)[0]
        trade_no = f"OES1S00042Z{tx.id}"
        self.assertEqual(tx.binance_trade_no, trade_no)
        expected = H1[2].replace("OES1S00042Z17", trade_no)
        self.assertEqual(call["body"].decode(), expected)
        self.assertEqual(call["url"], "https://bpay.binanceapi.com" + CREATE)
        headers = call["headers"]
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(headers["BinancePay-Certificate-SN"], API_KEY)
        self.assertRegex(headers["BinancePay-Nonce"], r"^[a-zA-Z]{32}$")
        self.assertRegex(headers["BinancePay-Timestamp"], r"^\d{13}$")
        self.assertEqual(
            headers["BinancePay-Signature"],
            utils.sign_request(
                SECRET,
                headers["BinancePay-Timestamp"],
                headers["BinancePay-Nonce"],
                call["body"],
            ),
        )
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.state_message, "Waiting for the payment in Binance.")
        self.assertEqual(tx.provider_reference, PREPAY_ID)
        self.assertEqual(tx.binance_order_currency, "USDT")
        self.assertAlmostEqual(tx.binance_order_amount, 19.18699187, places=8)
        self.assertEqual(tx.binance_fiat_currency, "DOP")
        self.assertEqual(tx.binance_fiat_amount, 1180.0)
        self.assertEqual(tx.binance_checkout_url, CHECKOUT_URL)
        self.assertEqual(
            tx.binance_qr_content, "https://app.binance.com/qr/dplkficticio01"
        )
        self.assertEqual(
            tx.binance_universal_url,
            "https://app.binance.com/payment/secpay?linkToken=FICTICIO",
        )
        self.assertTrue(tx.binance_deeplink.startswith("bnc://"))
        self.assertTrue(tx.binance_qr_link)
        self.assertGreater(tx.binance_expire_at, datetime.now())

        processing_values = tx._get_processing_values()
        form = self._extract_values_from_html_form(
            processing_values["redirect_form_html"]
        )
        self.assertEqual(form["method"], "get")
        self.assertEqual(form["action"], CHECKOUT_URL)

    def test_05_goods_name_without_sale_order(self):
        """R31: with no sale order linked, the goods name is "Pago <reference>";
        the description and goods name are cleaned."""
        with self._patch_sale_order(False):
            self.pay('INV/2026/"7"')
        body = self.fake.calls_to(CREATE)[0]["json"]
        self.assertEqual(body["goodsDetails"][0]["goodsName"], "Pago INV/2026/7")
        self.assertEqual(body["goodsDetails"][0]["referenceGoodsId"], "INV/2026/7")
        self.assertEqual(
            body["description"], "Panadería Ficticia del Caribe: INV/2026/7"
        )
        self.assertEqual(body["passThroughInfo"], 'INV/2026/"7"')
        self.assertNotIn("supportPayCurrency", body)
        self.assertNotIn("orderExpireTime", body)
        self.assertNotIn("buyer", body)

    def test_34_query_string_as_hidden_inputs(self):
        """R34: the checkout URL's query parameters become hidden inputs."""
        self.fake.set(
            CREATE,
            self.create_order_answer(
                checkoutUrl="https://pay.binance.com/en/checkout?ref=ab&x=1"
            ),
        )
        tx = self.pay()
        form = self._extract_values_from_html_form(
            tx._get_processing_values()["redirect_form_html"]
        )
        self.assertEqual(form["action"], "https://pay.binance.com/en/checkout")
        self.assertEqual(form["inputs"], {"ref": "ab", "x": "1"})

    def test_07_local_rate(self):
        """Test 7 (R22): with the own rate, 1,180.00 DOP at 61.50 DOP per coin
        sends orderAmount 19.18699187 and no fiat fields; with no rate, the
        transaction goes to error with M10. BTC stands in for USDT: Community
        limits currency names to 3 characters (see the PR)."""
        btc = self.env["res.currency"].create(
            {"name": "BTC", "symbol": "BTC", "rounding": 0.000001}
        )
        self.binance.write(
            {"binance_pricing_mode": "local_rate", "binance_order_currency_id": btc.id}
        )
        tx = self.pay()
        self.assertEqual(tx.state, "error")
        self.assertEqual(
            tx.state_message, "No rate is available to convert DOP to BTC."
        )
        self.assertFalse(self.fake.calls_to(CREATE))

        self.env["res.currency.rate"].create(
            {
                "currency_id": btc.id,
                "company_id": self.company_do.id,
                "name": date(2026, 1, 1),
                "rate": 1 / 61.5,
            }
        )
        self.fake.set(
            CREATE,
            self.create_order_answer(
                currency="BTC", fiatCurrency=None, fiatAmount=None
            ),
        )
        tx = self.pay("S00042-1")
        raw = self.fake.calls_to(CREATE)[0]["body"].decode()
        self.assertIn('"orderAmount":19.18699187,"currency":"BTC"', raw)
        self.assertNotIn("fiatAmount", raw)
        self.assertNotIn("fiatCurrency", raw)
        self.assertEqual(tx.state, "pending")
        self.assertEqual(tx.binance_order_currency, "BTC")

    def test_23_crypto_document(self):
        """R23: a document in a crypto order currency is sent with its own amount
        and currency, whatever the pricing mode."""
        btc = self.env["res.currency"].create(
            {"name": "BTC", "symbol": "BTC", "rounding": 0.000001, "active": True}
        )
        self.fake.set(CREATE, self.create_order_answer(currency="BTC", totalFee="12.5"))
        tx = self.pay("S00050", amount=12.5, currency=btc)
        raw = self.fake.calls_to(CREATE)[0]["body"].decode()
        self.assertIn('"orderAmount":12.50000000,"currency":"BTC"', raw)
        self.assertNotIn("fiat", raw)
        self.assertEqual(tx.state, "pending")

    def test_08_pay_coins(self):
        """Test 8 (R24): allowed coins are sent as supportPayCurrency."""
        self.binance.binance_pay_codes = "USDT,BNB"
        self.pay()
        raw = self.fake.calls_to(CREATE)[0]["body"].decode()
        self.assertIn('"supportPayCurrency":"USDT,BNB"', raw)

    def test_09_create_errors(self):
        """Test 9 (R33): a FAIL answer puts the transaction in error with the
        code's message; an unknown code gives M6; a timeout gives M7; an HTTP
        error status is a failure too."""
        self.quiet()
        self.fake.set(CREATE, fail("400201"))
        tx = self.pay()
        self.assertEqual(tx.state, "error")
        self.assertEqual(
            tx.state_message, "The order number is not valid or was already used."
        )
        self.assertEqual(tx._get_processing_values()["state"], "error")

        self.fake.set(CREATE, fail("499999", "Something odd"))
        tx = self.pay("S00042-2")
        self.assertEqual(
            tx.state_message,
            "Binance rejected the order (code 499999): Something odd",
        )

        self.fake.set(CREATE, requests.exceptions.Timeout())
        tx = self.pay("S00042-3")
        self.assertEqual(tx.state, "error")
        self.assertEqual(
            tx.state_message,
            "Binance could not be reached. Try again in a few minutes.",
        )

        self.fake.set(CREATE, (403, "<html>CloudFront</html>"))
        tx = self.pay("S00042-4")
        self.assertEqual(tx.state, "error")

        self.fake.set(
            CREATE,
            (200, {"status": "ERROR", "type": "SYS", "code": "123456789"}),
        )
        tx = self.pay("S00042-5")
        self.assertEqual(tx.state, "error")

    def test_26_secrets_not_logged(self):
        """Test 26 (R2): after a create-order call, the log has neither the
        secret key nor the signature, nor the API key."""
        with self.assertLogs("odoo.addons.payment_binance_merchant", "DEBUG") as logs:
            self.pay()
        signature = self.fake.calls_to(CREATE)[0]["headers"]["BinancePay-Signature"]
        text = "\n".join(logs.output)
        self.assertTrue(text)
        self.assertNotIn(SECRET, text)
        self.assertNotIn(signature, text)
        self.assertNotIn(API_KEY, text)


@tagged("post_install", "-at_install")
class TestOneOpenOrder(BinanceCommon):
    def setUp(self):
        super().setUp()
        self.quiet()

    def _same_document(self, prefix):
        return patch.object(
            self.registry["payment.transaction"],
            "_binance_same_document_domain",
            return_value=[("reference", "=like", f"{prefix}%")],
        )

    def test_22_close_earlier_order(self):
        """Test 22 (R35): paying S00043 again closes the earlier open order and
        creates a new one."""
        with self._same_document("S00043"):
            first = self.pay("S00043")
            second = self.pay("S00043-1")
        closes = self.fake.calls_to(CLOSE)
        self.assertEqual(len(closes), 1)
        self.assertEqual(
            closes[0]["body"].decode(),
            json.dumps(
                {"merchantTradeNo": first.binance_trade_no}, separators=(",", ":")
            ),
        )
        self.assertEqual(len(self.fake.calls_to(CREATE)), 2)
        self.assertEqual(second.state, "pending")
        self.assertEqual(first.state, "pending")

    def test_22_payment_under_way(self):
        """Test 22 (R35, M8): when the close answer is 400204, no new order is
        created and the new transaction is in error with M8."""
        with self._same_document("S00043"):
            self.pay("S00043")
            self.fake.set(CLOSE, fail("400204"))
            second = self.pay("S00043-1")
        self.assertEqual(len(self.fake.calls_to(CREATE)), 1)
        self.assertEqual(second.state, "error")
        self.assertEqual(
            second.state_message,
            "A Binance payment for this document is already under way. Wait a few "
            "minutes and check the document again.",
        )

    def test_22_close_failures_go_on(self):
        """R35: 400202, another failure or a timeout on close are logged and the
        new order is created anyway."""
        with self._same_document("S00043"):
            self.pay("S00043")
            for number, answer in enumerate(
                (fail("400202"), fail("400000"), requests.exceptions.Timeout())
            ):
                self.fake.set(CLOSE, answer)
                tx = self.pay(f"S00043-{number + 1}")
                self.assertEqual(tx.state, "pending")

    def test_r35_no_document_not_checked(self):
        """R35: a transaction with no linked document closes nothing."""
        tx = self.make_tx("FREE-1")
        self.assertIsNone(tx._binance_same_document_domain())
        self.pay("FREE-1-1")
        self.pay("FREE-1-2")
        self.assertFalse(self.fake.calls_to(CLOSE))

    def test_r31_urls(self):
        """R31: return, cancel and webhook URLs use the base URL."""
        tx = self.pay("S00044")
        body = self.fake.calls_to(CREATE)[0]["json"]
        self.assertEqual(
            body["returnUrl"],
            f"{BASE_URL}/payment/binance_merchant/return?ref={tx.binance_trade_no}",
        )
        self.assertEqual(body["cancelUrl"], body["returnUrl"])
        self.assertEqual(
            body["webhookUrl"], f"{BASE_URL}/payment/binance_merchant/webhook"
        )
        self.assertEqual(ok(True)[1]["data"], True)
