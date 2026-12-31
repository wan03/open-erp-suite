# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from urllib.parse import urlencode

from odoo.tests import HttpCase, tagged

from .common import PREPAY_ID, BinanceCommon, ok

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
