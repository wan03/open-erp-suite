# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Common data of specs/payment_crypto_treasury.md for M6 (sections E.3, E.4,
J and K): the ledger's fictional company of D.4, the provider "BTCPay Ejemplo"
with code ``btcpayserver`` and its places (E.3), and a fake BTCPay Server.

No test opens a connection (R5, R89): ``FakeGreenfield`` replaces the
provider's ``_crypto_http_request`` and answers the read-only GET calls of the
Greenfield API v1 with bodies shaped as its description shows them (invoices,
invoice payment methods, on-chain wallet transactions and wallet). It records
every request. Store ids, keys, invoice ids and amounts are made up.
"""

import re
from urllib.parse import urlsplit

from odoo.exceptions import UserError

from odoo.addons.account_crypto_reconcile.tests.common import CryptoReconcileCommon
from odoo.addons.payment_crypto_receipt.tests.common import CryptoReceiptCommon

HOST = "https://btcpay.tienda-ejemplo.test"
STORE = "TiendaEjemploStore0001"
PROVIDER_KEY = "clave-completa-ejemplo-0001"
READ_KEY = "clave-lectura-ejemplo-0001"
TX_DONE = "2027-01-15 14:00:00"
# test 17: invoice and payment (receivedDate 1800021600 = 2027-01-15 14:00 UTC)
INVOICE_17 = "InvEjemplo000000000017"
PAYMENT_17 = "aaaa000000000000000000000000000000000000000000000000000000000001-0"
TXID_17 = PAYMENT_17.split("-", maxsplit=1)[0]
# test 21: one invoice paid on-chain and through Lightning
INVOICE_21 = "InvEjemplo000000000021"
PAYMENT_21_CHAIN = "bbbb000000000000000000000000000000000000000000000000000000000002-1"
TXID_21 = PAYMENT_21_CHAIN.split("-", maxsplit=1)[0]
PAYMENT_21_LN = "cccc0000000000000000000000000000000000000000000000000000000000ln"
RECEIVED = 1800021600

ROUTES = [
    ("invoices", re.compile(r"^/stores/(?P<store>[^/]+)/invoices$")),
    ("invoice", re.compile(r"^/stores/(?P<store>[^/]+)/invoices/(?P<id>[^/]+)$")),
    (
        "methods",
        re.compile(
            r"^/stores/(?P<store>[^/]+)/invoices/(?P<id>[^/]+)/payment-methods$"
        ),
    ),
    (
        "wallet_txs",
        re.compile(
            r"^/stores/(?P<store>[^/]+)/payment-methods/BTC-CHAIN/wallet/transactions$"
        ),
    ),
    (
        "wallet",
        re.compile(r"^/stores/(?P<store>[^/]+)/payment-methods/BTC-CHAIN/wallet$"),
    ),
]


class FakeGreenfield:
    """An in-memory BTCPay Server store answering the read-only calls M6
    makes, as the Greenfield API v1 description shows them."""

    def __init__(self, store=STORE):
        self.store = store
        self.invoices = {}
        self.methods = {}
        self.wallet_transactions = []
        self.confirmed_balance = None
        self.requests = []
        self.down = False

    # set-up -----------------------------------------------------------
    def add_invoice(
        self, invoice_id, amount, methods, currency="USD", created=None, status=None
    ):
        self.invoices[invoice_id] = {
            "id": invoice_id,
            "storeId": self.store,
            "amount": amount,
            "currency": currency,
            "type": "Standard",
            "checkoutLink": f"{HOST}/i/{invoice_id}",
            "status": status or "Settled",
            "additionalStatus": "None",
            "createdTime": created if created is not None else RECEIVED - 300,
            "expirationTime": (created or RECEIVED - 300) + 900,
            "monitoringExpiration": (created or RECEIVED - 300) + 86400,
            "metadata": {"orderId": invoice_id},
        }
        self.methods[invoice_id] = methods
        return self.invoices[invoice_id]

    @staticmethod
    def method(
        method_id, currency, rate, payments, fee="0.00000000", paid=None, amount=None
    ):
        """One element of the payment-methods answer."""
        total = paid or (payments[0]["value"] if payments else "0")
        return {
            "paymentMethodId": method_id,
            "currency": currency,
            "rate": rate,
            "amount": amount or total,
            "due": "0",
            "paymentMethodPaid": total,
            "totalPaid": total,
            "paymentMethodFee": fee,
            "destination": f"destino-ejemplo-{method_id.lower()}",
            "paymentLink": f"ejemplo:{method_id.lower()}",
            "activated": True,
            "additionalData": {},
            "payments": payments,
        }

    @staticmethod
    def payment(payment_id, value, received=RECEIVED, status="Settled", fee=None):
        return {
            "id": payment_id,
            "receivedDate": received,
            "value": value,
            "fee": fee or "0.00000000",
            "status": status,
            "destination": "destino-ejemplo",
        }

    # the server -------------------------------------------------------
    def __call__(self, provider, method, url, headers=None, params=None, body=None):
        params = dict(params or {})
        parts = urlsplit(url)
        path = parts.path
        self.requests.append(
            {
                "method": method,
                "url": url,
                "host": f"{parts.scheme}://{parts.netloc}",
                "path": path,
                "headers": dict(headers or {}),
                "params": params,
            }
        )
        if self.down:
            raise UserError(provider._crypto_btcpay_message_unreachable("timeout"))
        if not path.startswith("/api/v1/"):
            return 404, None
        path = path[len("/api/v1") :]
        for name, pattern in ROUTES:
            match = pattern.match(path)
            if match:
                if match["store"] != self.store:
                    return 403, {"code": "missing-permission", "message": "No"}
                return getattr(self, f"_answer_{name}")(match, params)
        return 404, {"code": "not-found", "message": "Not found"}

    def _answer_invoices(self, match, params):
        status = params.get("status")
        start = int(params["startDate"]) if "startDate" in params else None
        end = int(params["endDate"]) if "endDate" in params else None
        found = [
            invoice
            for invoice in sorted(
                self.invoices.values(), key=lambda inv: inv["createdTime"]
            )
            if (not status or invoice["status"] == status)
            and (start is None or invoice["createdTime"] >= start)
            and (end is None or invoice["createdTime"] <= end)
        ]
        skip = int(params.get("skip") or 0)
        take = int(params.get("take") or 50)
        return 200, found[skip : skip + take]

    def _answer_invoice(self, match, params):
        invoice = self.invoices.get(match["id"])
        if not invoice:
            return 404, {"code": "invoice-not-found", "message": "Invoice not found"}
        return 200, invoice

    def _answer_methods(self, match, params):
        if match["id"] not in self.invoices:
            return 404, {"code": "invoice-not-found", "message": "Invoice not found"}
        return 200, self.methods[match["id"]]

    def _answer_wallet_txs(self, match, params):
        wanted = params.get("statusFilter")
        return 200, [
            tx
            for tx in self.wallet_transactions
            if not wanted or tx["status"] == wanted
        ]

    def _answer_wallet(self, match, params):
        return 200, {
            "balance": self.confirmed_balance,
            "unconfirmedBalance": "0.00000000",
            "confirmedBalance": self.confirmed_balance,
            "label": "Billetera de ejemplo",
        }

    # what tests read --------------------------------------------------
    def calls(self, kind):
        return [
            request
            for request in self.requests
            if any(
                name == kind and pattern.match(request["path"][len("/api/v1") :])
                for name, pattern in ROUTES
            )
        ]


class BTCPayReceiptCommon(CryptoReceiptCommon, CryptoReconcileCommon):
    """E.3 with a real BTCPay provider: "BTCPay Ejemplo", code
    ``btcpayserver``, journal "BTCPay", outstanding receipts 1109.01,
    ``BTC:bitcoin`` to P-BTC-W, ``BTC:lightning`` to "BTCPay – Lightning",
    ``XMR:monero`` to P-XMR-W. The confirmed policy of D.4 comes from M5's
    common data."""

    # R89: tests that check the refusal of real calls set it to False
    use_fake_server = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["payment_btcpayserver_crypto_receipt"], ["es_DO"], overwrite=True
        )
        # M2's stand-in provider (code "none") keeps its places, under another
        # name; the provider of these tests is BTCPay's own.
        cls.env["payment.provider"].browse(
            cls.btcpay.id
        ).sudo().name = "Proveedor de prueba de M2"
        cls.btcpay = cls.make_btcpay_provider("BTCPay Ejemplo", "BTCPay", "BTCS")
        cls.map_place(cls.btcpay, cls.btc, "bitcoin", cls.p_btc_w)
        cls.map_place(cls.btcpay, cls.btc, "lightning", cls.p_btc_ln)
        cls.map_place(cls.btcpay, cls.xmr, "monero", cls.p_xmr_w)

    def setUp(self):
        super().setUp()
        # M2's tests replace the glue; these tests use M6's own.
        self.patch(
            type(self.env["payment.transaction"]),
            "_crypto_receipt_lines",
            self.default_receipt_lines,
        )
        self.server = FakeGreenfield()
        if self.use_fake_server:
            server = self.server

            def fake_request(provider, *args, **kwargs):
                return server(provider, *args, **kwargs)

            self.patch(
                type(self.env["payment.provider"]), "_crypto_http_request", fake_request
            )

    @classmethod
    def make_btcpay_provider(cls, name, journal_name, code, company=None):
        """A BTCPay provider set up by hand (no setup wizard, no webhook): its
        server, store and key are in place from the start."""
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
            .with_context(btcpay_skip_webhook_sync=True)
            .create(
                {
                    "name": name,
                    "code": "btcpayserver",
                    "state": "disabled",
                    "company_id": company.id,
                    "btcpay_location": HOST,
                    "btcpay_store_id": STORE,
                    "btcpay_api_key": PROVIDER_KEY,
                    "btcpay_webhook_id": "manual",
                    "btcpay_webhook_secret": "secreto-ejemplo",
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
        provider.with_context(btcpay_skip_webhook_sync=True).state = "test"
        assert provider.journal_id == journal
        return provider.with_env(cls.env)

    # ------------------------------------------------------------------
    def invoice_17(self):
        """Test 17's BTCPay invoice: one on-chain payment of 0.00200000 BTC
        at 50,000.00 USD per BTC."""
        server = self.server
        return server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [server.payment(PAYMENT_17, "0.00200000")],
                    fee="0.00000000",
                )
            ],
        )

    def invoice_21(self, received=RECEIVED + 3600):
        """Test 21's BTCPay invoice: 0.00100000 BTC on-chain and 0.00100000
        BTC through Lightning, both at 50,000.00."""
        server = self.server
        return server.add_invoice(
            INVOICE_21,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [server.payment(PAYMENT_21_CHAIN, "0.00100000", received)],
                    amount="0.00200000",
                ),
                server.method(
                    "BTC-LN",
                    "BTC",
                    "50000.00",
                    [server.payment(PAYMENT_21_LN, "0.00100000", received)],
                    amount="0.00200000",
                ),
            ],
            created=received - 300,
        )

    def transaction(self, provider, *args, **kwargs):
        """M2's transaction helper, with the coin check of
        ``payment_btcpay_coins`` (when installed) turned off with its own
        context key: these tests are about the receipt, and the payment
        method of the transaction is M2's stand-in, not one of that module's
        coins. Without that module the key does nothing."""
        env = self.env
        self.env = env(context=dict(env.context, btcpay_skip_offer_check=True))
        try:
            return super().transaction(provider, *args, **kwargs)
        finally:
            self.env = env

    def pay(self, invoice_id, document=None, when=TX_DONE, amount=None):
        """The BTCPay transaction of a BTCPay invoice for a customer invoice,
        done and post-processed (Community's payment, then M2 and M6)."""
        document = document or self.w1_invoice()
        tx = self.transaction(self.btcpay, document, invoice_id, amount=amount)
        self.settle(tx, when)
        return tx
