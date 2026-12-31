# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of specs/payment_crypto_treasury.md for M7 (sections E.3, E.5,
J and K): the ledger's fictional company of D.4, the provider "Binance Pay
Ejemplo" with the Binance Pay provider's code and the place ``USDT:internal``
to P-USDT-B (E.3), and a fake Binance Pay.

No test opens a connection (R5, R89): ``FakeBinancePay`` replaces the
provider's ``_crypto_http_request`` and answers the order query v2 with the
body Binance Pay documents (``status``, ``code``, ``data``, ``errorMessage``).
It records every request. Keys, order numbers and amounts are made up.
"""

from odoo.exceptions import UserError

from odoo.addons.account_crypto_reconcile.tests.common import CryptoReconcileCommon
from odoo.addons.payment_binance_merchant import const
from odoo.addons.payment_binance_merchant.models.payment_provider import (
    BinanceAnswer,
)
from odoo.addons.payment_crypto_receipt.tests.common import CryptoReceiptCommon

TX_DONE = "2027-01-15 14:00:00"
# test 18
PREPAY_18 = "383729303729303"
TRANSACTION_18 = "23729202729220282"
TRADE_NO_18 = "OES1FAC2027000021"
TRANSACT_18 = 1800021600000  # 2027-01-15 14:00:00 UTC, in milliseconds
CREATE_18 = TRANSACT_18 - 120000


class FakeBinancePay:
    """Binance Pay's order query v2, in memory: one order per prepay id."""

    def __init__(self):
        self.orders = {}
        self.requests = []
        self.down = False

    def add_order(
        self,
        prepay_id,
        amount,
        currency="USDT",
        commission="0",
        status="PAID",
        trade_no=None,
        transaction_id=None,
        transact_time=TRANSACT_18,
        create_time=None,
    ):
        """An order as the order query's ``data`` documents it."""
        self.orders[prepay_id] = {
            "merchantId": 98765432,
            "prepayId": prepay_id,
            "transactionId": transaction_id or f"T{prepay_id}",
            "merchantTradeNo": trade_no or f"OES1{prepay_id[-10:]}",
            "status": status,
            "currency": currency,
            "orderAmount": amount,
            "openUserId": "usuario-ejemplo-0001",
            "passThroughInfo": "",
            "transactTime": transact_time,
            "createTime": create_time or transact_time - 120000,
            "paymentInfo": {
                "payerId": 1001,
                "payMethod": "funding",
                "paymentInstructions": [
                    {"currency": currency, "amount": amount, "price": "1"}
                ],
                "channel": "DEFAULT",
            },
            "commission": commission,
        }
        return self.orders[prepay_id]

    def __call__(self, provider, method, url, headers=None, params=None, body=None):
        self.requests.append(
            {
                "provider": provider,
                "method": method,
                "url": url,
                "body": dict(body or {}),
            }
        )
        if self.down:
            raise UserError(provider._binance_unreachable_message())
        if method != "POST" or url != const.ENDPOINT_QUERY_ORDER:
            return BinanceAnswer(404, {"status": "FAIL", "code": "404"})
        order = self.orders.get((body or {}).get("prepayId"))
        if not order:
            return BinanceAnswer(
                200,
                {
                    "status": "FAIL",
                    "code": "400202",
                    "errorMessage": "Order not found.",
                },
            )
        return BinanceAnswer(
            200, {"status": "SUCCESS", "code": "000000", "data": dict(order)}
        )


class BinanceReceiptCommon(CryptoReceiptCommon, CryptoReconcileCommon):
    """E.3 with a real Binance Pay provider: "Binance Pay Ejemplo", journal
    "Binance Pay", outstanding receipts 1109.01, ``USDT:internal`` to
    P-USDT-B. The confirmed policy of D.4 comes from M5's common data."""

    # R89: tests that check the refusal of real calls set it to False
    use_fake_server = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["payment_binance_merchant", "payment_binance_merchant_crypto_receipt"],
            ["es_DO"],
            overwrite=True,
        )
        cls.env["payment.provider"].browse(
            cls.binance.id
        ).sudo().name = "Proveedor de prueba de M2"
        cls.binance = cls.make_binance_provider(
            "Binance Pay Ejemplo", "Binance Pay", "BNPS"
        )
        cls.map_place(cls.binance, cls.usdt, "internal", cls.p_usdt_b)

    def setUp(self):
        super().setUp()
        # M2's tests replace the glue; these tests use M7's own.
        self.patch(
            type(self.env["payment.transaction"]),
            "_crypto_receipt_lines",
            self.default_receipt_lines,
        )
        self.server = FakeBinancePay()
        if self.use_fake_server:
            server = self.server

            def fake_request(provider, *args, **kwargs):
                return server(provider, *args, **kwargs)

            self.patch(
                type(self.env["payment.provider"]), "_crypto_http_request", fake_request
            )

    @classmethod
    def make_binance_provider(cls, name, journal_name, code, company=None):
        company = company or cls.company
        journal = cls.env["account.journal"].create(
            {
                "name": journal_name,
                "code": code,
                "type": "bank",
                "company_id": company.id,
            }
        )
        provider = (
            cls.env["payment.provider"]
            .sudo()
            .create(
                {
                    "name": name,
                    "code": const.PROVIDER_CODE,
                    "state": "disabled",
                    "company_id": company.id,
                    "binance_api_key": "CLAVEPUBLICAEJEMPLO0000000000001",
                    "binance_secret_key": "secreto-de-ejemplo-binance-0000000001",
                    "binance_trade_prefix": "OES1",
                }
            )
        )
        receipts = company._crypto_outstanding_accounts()[0]
        cls.env["account.payment.method.line"].create(
            {
                "name": name,
                "payment_method_id": cls.env.ref(
                    "account.account_payment_method_manual_in"
                ).id,
                "journal_id": journal.id,
                "payment_provider_id": provider.id,
                "payment_account_id": receipts.id,
            }
        )
        provider.state = "test"
        assert provider.journal_id == journal
        return provider.with_env(cls.env)

    # ------------------------------------------------------------------
    def binance_tx(
        self,
        document,
        prepay_id,
        order_amount,
        order_currency="USDT",
        trade_no=None,
        fiat=False,
    ):
        """The transaction the Binance Pay provider keeps for an order it
        created for a document (R51: ``provider_reference`` = ``prepayId``)."""
        tx = self.transaction(self.binance, document, prepay_id)
        tx.sudo().write(
            {
                "binance_trade_no": trade_no or f"OES1{prepay_id[-10:]}",
                "binance_order_currency": order_currency,
                "binance_order_amount": float(order_amount),
                "binance_fiat_currency": document.currency_id.name if fiat else False,
                "binance_fiat_amount": document.amount_residual if fiat else 0.0,
            }
        )
        return tx

    def order_18(self):
        """Test 18's order: 250.00 USDT paid, commission 2.50 USDT."""
        return self.server.add_order(
            PREPAY_18,
            "250.00",
            commission="2.50",
            trade_no=TRADE_NO_18,
            transaction_id=TRANSACTION_18,
            transact_time=TRANSACT_18,
            create_time=CREATE_18,
        )

    def w2_invoice(self):
        """FAC/2027/00002: USD 250.00 dated 2027-01-15 (W2)."""
        return self.invoice("out_invoice", self.customer, 250.00, "2027-01-15")
