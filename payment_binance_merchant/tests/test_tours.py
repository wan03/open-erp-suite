# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import threading
import time
from unittest.mock import patch
from urllib.parse import urlencode

import requests

from odoo.tests import HttpCase, tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME

from .common import PREPAY_ID, W1, BinanceCommon, ok

CREATE = "/binancepay/openapi/v3/order"
QUERY = "/binancepay/openapi/v2/order/query"


@tagged("post_install", "-at_install")
class TestTours(BinanceCommon, HttpCase):
    def test_tour_setup(self):
        """Tests 24 and 25 in the browser (R4, R10-R12, R15, R16): the
        administrator reads the notice, confirms the requirements in the decision
        form and enables the provider."""
        provider = self.env.ref(
            "payment_binance_merchant.payment_provider_binance_merchant"
        )
        provider.write(
            {
                "binance_api_key": "PUBKEYFICTICIA0000000000000000002",
                "binance_secret_key": "fictitious-secret",
                "state": "test",
            }
        )
        provider.company_id.country_id = self.env.ref("base.us")
        if "journal_id" in provider._fields:
            # With account_payment installed, the first read of the journal
            # creates its payment method line. In the browser that happens on a
            # read-only cursor: Odoo retries, but logs an error.
            self.assertTrue(provider.journal_id)
            self.env.flush_all()
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{provider.id}",
            "payment_binance_merchant_setup_tour",
            login="admin",
        )
        self.assertEqual(provider.state, "enabled")
        decision = provider.binance_decision_ids
        self.assertEqual(decision.option, "confirmed")
        self.assertEqual(decision.user_id.login, "admin")

    def test_tour_payment(self):
        """Tests 5 and 20 in the browser (R31-R34, R40, R60): pay a payment link
        with Binance Pay; the fake checkout sends the customer back, the query
        answers PAID and the payment is confirmed."""
        base = self.base_url()

        def create(body):
            trade_no = body["merchantTradeNo"]
            return self.create_order_answer(
                checkoutUrl=f"{base}/payment/binance_merchant/return?ref={trade_no}"
            )

        def query(body):
            return ok(
                {
                    "prepayId": PREPAY_ID,
                    "merchantTradeNo": body["merchantTradeNo"],
                    "status": "PAID",
                    "currency": "USDT",
                    "orderAmount": "19.18699187",
                    "transactionId": "M_P_900000000000000002",
                    "commission": "0",
                    "transactTime": 1798700290000,
                    "paymentInfo": {"payMethod": "funding"},
                }
            )

        self.fake.set(CREATE, create)
        self.fake.set(QUERY, query)
        amount = 1180.0
        params = {
            "reference": "LINK-1180",
            "amount": amount,
            "currency_id": self.currency_dop.id,
            "partner_id": self.customer.id,
            "company_id": self.company_do.id,
            "access_token": self._generate_test_access_token(
                self.customer.id, amount, self.currency_dop.id
            ),
        }
        self.start_tour(
            f"/payment/pay?{urlencode(params)}",
            "payment_binance_merchant_payment_tour",
        )
        tx = self.env["payment.transaction"].search(
            [("provider_id", "=", self.binance.id)], limit=1
        )
        self.assertEqual(tx.state, "done")
        self.assertEqual(len(self.fake.calls_to(CREATE)), 1)
        self.assertEqual(len(self.fake.calls_to(QUERY)), 1)


class OwnPageTourMixin:
    """Test 32 through the browser (R80, R81): pay a payment link with the own
    page; the fake webhook marks the transaction done while the page is open, and
    the page lands on /payment/status."""

    def _start_own_page_tour(self, tour, expire_in_ms=3600000, send_webhook=True):
        self.binance.binance_checkout_page = "own"

        def create(body):
            return self.create_order_answer(
                expireTime=int(time.time() * 1000) + expire_in_ms
            )

        self.fake.set(CREATE, create)
        timers = []
        page_values = self.registry["payment.transaction"]._binance_pay_page_values

        def post_webhook(trade_no):
            body = W1[2].replace("OES1S00042Z17", trade_no)
            # As Binance would: a request of its own, outside the test thread
            # (url_open only works in it), carrying the tour's test cookie.
            with requests.Session() as session:
                session.cookies.set(TEST_CURSOR_COOKIE_NAME, self.http_request_key)
                session.post(
                    self.base_url() + "/payment/binance_merchant/webhook",
                    data=body.encode(),
                    headers=self.webhook_headers(body),
                    timeout=30,
                )

        def served(tx_self):
            # The webhook comes once the customer has the page in front of them.
            values = page_values(tx_self)
            if send_webhook and not timers:
                timer = threading.Timer(1.0, post_webhook, (tx_self.binance_trade_no,))
                timers.append(timer)
                timer.start()
            return values

        amount = 1180.0
        params = {
            "reference": "LINK-QR",
            "amount": amount,
            "currency_id": self.currency_dop.id,
            "partner_id": self.customer.id,
            "company_id": self.company_do.id,
            "access_token": self._generate_test_access_token(
                self.customer.id, amount, self.currency_dop.id
            ),
        }
        with patch.object(
            self.registry["payment.transaction"],
            "_binance_pay_page_values",
            autospec=True,
            side_effect=served,
        ):
            self.start_tour(f"/payment/pay?{urlencode(params)}", tour)
        for timer in timers:
            timer.join()
        return self.env["payment.transaction"].search(
            [("provider_id", "=", self.binance.id)], limit=1
        )


@tagged("post_install", "-at_install")
class TestTourOwnPage(OwnPageTourMixin, BinanceCommon, HttpCase):
    def test_tour_own_page(self):
        """Test 32 (R80): the QR page, then /payment/status once paid."""
        tx = self._start_own_page_tour("payment_binance_merchant_own_page_tour")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.binance_transaction_id, "M_P_900000000000000001")

    def test_tour_own_page_expired(self):
        """R80 (M20): when the countdown ends the page says so and links back to
        the document."""
        tx = self._start_own_page_tour(
            "payment_binance_merchant_own_page_expired_tour",
            expire_in_ms=8000,
            send_webhook=False,
        )
        self.assertEqual(tx.state, "pending")


@tagged("post_install", "-at_install")
class TestTourOwnPagePhone(OwnPageTourMixin, BinanceCommon, HttpCase):
    browser_size = "375x667"
    touch_enabled = True

    def test_tour_own_page_phone(self):
        """Test 32 on a phone (R81): the app button above the QR code."""
        tx = self._start_own_page_tour("payment_binance_merchant_own_page_phone_tour")
        self.assertEqual(tx.state, "done")
