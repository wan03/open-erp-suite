# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Common data and the fake BTCPay of the spec's section 15.1.

The fake replaces every HTTP call of the Greenfield client: it records method,
URL, headers and JSON body of each call, keeps the invoices it created, and
answers by the published schemas. A URL the test does not foresee is recorded
in ``unexpected`` and fails the test. Names, keys and amounts are fictional.
"""

import copy
import hashlib
import hmac
import json
import time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests

from odoo import Command, fields
from odoo.tests import new_test_user

from odoo.addons.account_payment.tests.common import AccountPaymentCommon
from odoo.addons.payment.tests.http_common import PaymentHttpCommon

HOST = "https://btcpay.ejemplo.test"
STORE = "STORE1"
API_KEY = "TEST-API-KEY-0001"
WEBHOOK_SECRET = "test-webhook-secret"
NOW = "2026-12-01 12:00:00"
NOW_TS = 1796126400

RATES = {
    "BTC_DOP": "5900000.00",
    "USDT_DOP": "59.00",
    "XMR_DOP": "11800.00",
    "BTC_USD": "100000.00",
    "USDT_USD": "1.00",
    "XMR_USD": "200.00",
}
CRYPTO_OF = {
    "BTC-CHAIN": "BTC",
    "BTC-LN": "BTC",
    "BTC-LNURL": "BTC",
    "USDT-TRON": "USDT",
    "USDT-ETHEREUM": "USDT",
    "USDT-POLYGON": "USDT",
    "USDT-BSC": "USDT",
    "USDT-CHAIN": "USDT",
    "XMR-CHAIN": "XMR",
}
PERMISSIONS = [
    "btcpay.store.canviewinvoices",
    "btcpay.store.cancreateinvoice",
    "btcpay.store.canmodifyinvoices",
    "btcpay.store.webhooks.canmodifywebhooks",
    "btcpay.store.canviewstoresettings",
    "btcpay.store.cancreatenonapprovedpullpayments",
]


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body
        self.content = b"" if body is None else json.dumps(body).encode()
        self.text = self.content.decode()

    def json(self):
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body


class FakeBTCPay:
    """BTCPay Server as the Greenfield API describes it, in memory."""

    def __init__(self):
        self.calls = []
        self.unexpected = []
        self.invoices = {}
        self.paid = {}  # invoice id -> {method id: crypto amount paid}
        self.fees = {}  # invoice id -> {method id: network fee}
        self.store_methods = ["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"]
        self.rates = dict(RATES)
        self.failures = {}  # (method, path fragment) -> HTTP status
        self.counter = 0
        # Where the fake's checkout pages live (BTCPay by default; the tour
        # points them to the local return route).
        self.checkout_link_base = f"{HOST}/i/"

    _STATE = ("invoices", "paid", "fees", "store_methods", "rates", "failures")

    def save(self):
        return copy.deepcopy(
            {name: getattr(self, name) for name in self._STATE}
            | {"counter": self.counter}
        )

    def load(self, state):
        for name, value in state.items():
            setattr(self, name, value)
        self.calls = []
        self.unexpected = []

    # === helpers for the tests === #

    def set_invoice(self, invoice_id, **values):
        self.invoices[invoice_id].update(values)
        return self.invoices[invoice_id]

    def calls_to(self, method, fragment):
        return [c for c in self.calls if c["method"] == method and fragment in c["url"]]

    # === transport === #

    def request(self, method, url, headers=None, json=None, timeout=None):
        assert timeout, "every Greenfield request must have a timeout"
        self.calls.append(
            {"method": method, "url": url, "headers": dict(headers or {}), "json": json}
        )
        split = urlsplit(url)
        prefix = f"{HOST}/api/v1"
        if not url.startswith(prefix):
            self.unexpected.append((method, url))
            raise requests.exceptions.ConnectionError("unknown host")
        path = split.path[len("/api/v1") :]
        query = {k: v[0] for k, v in parse_qs(split.query).items()}
        for (f_method, fragment), status in self.failures.items():
            if f_method == method and fragment in path:
                return FakeResponse(status, {"code": "error", "message": "Fallo"})
        if (headers or {}).get("Authorization") != f"token {API_KEY}":
            return FakeResponse(401, {"code": "unauthenticated", "message": "No"})
        answer = self._route(method, path, query, json)
        if answer is None:
            self.unexpected.append((method, url))
            return FakeResponse(404, {"code": "not-found", "message": "Unknown"})
        return answer

    def _route(self, method, path, query, body):
        parts = path.strip("/").split("/")
        if path == "/health" and method == "GET":
            return FakeResponse(200, {"synchronized": True})
        if path == "/api-keys/current" and method == "GET":
            return FakeResponse(
                200,
                {
                    "label": "Clave",
                    "permissions": [f"{p}:{STORE}" for p in PERMISSIONS],
                },
            )
        if path == "/server/info" and method == "GET":
            return FakeResponse(
                200,
                {
                    "version": "2.5.1",
                    "fullySynched": True,
                    "supportedPaymentMethods": [
                        "BTC-CHAIN",
                        "BTC-LN",
                        "BTC-LNURL",
                        "USDT-TRON",
                        "XMR-CHAIN",
                    ],
                },
            )
        if parts[:1] == ["invoices"]:
            # Non-store-scoped invoice routes (BTCPay 2.x).
            return self._invoice_route(method, parts[1:], body)
        if parts[:2] != ["stores", STORE]:
            return FakeResponse(404, {"code": "store-not-found", "message": "No"})
        rest = parts[2:]
        if not rest and method == "GET":
            return FakeResponse(
                200,
                {
                    "id": STORE,
                    "name": "Tienda Demo",
                    "networkFeeMode": "MultiplePaymentsOnly",
                    "paymentTolerance": 0,
                    "speedPolicy": "MediumSpeed",
                    "invoiceExpiration": 900,
                    "monitoringExpiration": 86400,
                },
            )
        if rest == ["payment-methods"] and method == "GET":
            if query.get("onlyEnabled") != "true":
                return None
            return FakeResponse(
                200,
                [{"paymentMethodId": m, "enabled": True} for m in self.store_methods],
            )
        if rest == ["rates"] and method == "GET":
            pair = query.get("currencyPair")
            rate = self.rates.get(pair)
            return FakeResponse(
                200,
                [
                    {
                        "currencyPair": pair,
                        "rate": rate,
                        "errors": [] if rate else ["No rate available"],
                    }
                ],
            )
        if rest == ["invoices"] and method == "POST":
            return self._create_invoice(body)
        if rest[:1] == ["invoices"]:
            return self._invoice_route(method, rest[1:], body)
        if rest[:1] == ["webhooks"] and len(rest) == 2 and method == "GET":
            return FakeResponse(
                200,
                {
                    "id": rest[1],
                    "enabled": True,
                    "url": "http://localhost/payment/btcpay/webhook",
                    "authorizedEvents": {"everything": False, "specificEvents": []},
                },
            )
        return None

    def _create_invoice(self, body):
        self.counter += 1
        invoice_id = f"INV{self.counter}"
        checkout = copy.deepcopy(body.get("checkout") or {})
        now = int(time.time())
        invoice = {
            "id": invoice_id,
            "storeId": STORE,
            "amount": body["amount"],
            "currency": body["currency"],
            "metadata": copy.deepcopy(body.get("metadata") or {}),
            "checkout": checkout,
            "status": "New",
            "additionalStatus": "None",
            "paidAmount": "0.00",
            "checkoutLink": f"{self.checkout_link_base}{invoice_id}",
            "createdTime": now,
            "expirationTime": now + 60 * checkout.get("expirationMinutes", 15),
            "monitoringExpiration": now
            + 60 * checkout.get("monitoringMinutes", 1440)
            + 60 * checkout.get("expirationMinutes", 15)
            - 60 * checkout.get("expirationMinutes", 15),
        }
        self.invoices[invoice_id] = invoice
        return FakeResponse(200, copy.deepcopy(invoice))

    def _invoice_route(self, method, rest, body):
        invoice = self.invoices.get(rest[0]) if rest else None
        if not invoice:
            return FakeResponse(404, {"code": "invoice-not-found", "message": "No"})
        if len(rest) == 1 and method == "GET":
            return FakeResponse(200, copy.deepcopy(invoice))
        if rest[1:] == ["payment-methods"] and method == "GET":
            return FakeResponse(200, self._payment_methods(invoice))
        return None

    def _payment_methods(self, invoice):
        methods = invoice["checkout"].get("paymentMethods") or ["BTC-CHAIN"]
        paid = self.paid.get(invoice["id"], {})
        fees = self.fees.get(invoice["id"], {})
        answer = []
        for method_id in methods:
            crypto = CRYPTO_OF.get(method_id, "BTC")
            rate = Decimal(self.rates.get(f"{crypto}_{invoice['currency']}") or "1")
            due = (Decimal(str(invoice["amount"])) / rate).quantize(Decimal("1e-8"))
            method_paid = Decimal(paid.get(method_id, "0"))
            answer.append(
                {
                    "paymentMethodId": method_id,
                    "currency": crypto,
                    "rate": str(rate),
                    "amount": f"{due:.8f}",
                    "paymentMethodPaid": f"{method_paid:.8f}",
                    "totalPaid": f"{method_paid:.8f}",
                    "due": f"{max(due - method_paid, Decimal(0)):.8f}",
                    "paymentMethodFee": fees.get(method_id, "0.00000000"),
                    "payments": [
                        {
                            "id": f"{invoice['id']}-{method_id}-1",
                            "receivedDate": NOW_TS,
                            "value": f"{method_paid:.8f}",
                            "status": "Settled",
                        }
                    ]
                    if method_paid
                    else [],
                }
            )
        return answer


def sign(body, secret=WEBHOOK_SECRET):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class BTCPayCoinsCommon(AccountPaymentCommon):
    """Company C1 (Dominican Republic, DOP), users, contacts, invoices F1-F4
    and the provider B1 of the spec's section 15.1."""

    chart_template = "generic_coa"

    @classmethod
    def setup_independent_company(cls, **kwargs):
        dop = cls.env.ref("base.DOP")
        dop.active = True
        return super().setup_independent_company(
            country_id=cls.env.ref("base.do").id, currency_id=dop.id, **kwargs
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = FakeBTCPay()
        cls.startClassPatcher(
            patch(
                "odoo.addons.payment_btcpayserver.models.libs.greenfield_client"
                ".requests",
                SimpleNamespace(
                    request=cls.fake.request, exceptions=requests.exceptions
                ),
            )
        )
        cls.env["res.lang"]._activate_lang("es_DO")
        if "website" in cls.env:
            # With a website installed, portal pages speak the website's
            # languages: the business publishes it in Spanish too (#295).
            cls.env["website"].get_current_website().language_ids |= cls.env[
                "res.lang"
            ]._lang_get("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["payment", "payment_btcpayserver", "payment_btcpay_coins"],
            ["es_DO"],
            overwrite=True,
        )
        cls.c1 = cls.env.company
        cls.c1.name = "Demo Company"
        cls.c1.partner_id.lang = "es_DO"
        cls.dop = cls.c1.currency_id
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.env["res.currency.rate"].search(
            [("currency_id", "in", (cls.usd | cls.dop).ids)]
        ).unlink()
        cls.env["res.currency.rate"].create(
            {
                "name": "2026-01-01",
                "currency_id": cls.usd.id,
                "company_id": cls.c1.id,
                "inverse_company_rate": 60.0,
            }
        )
        cls.env.user.write({"tz": "America/Santo_Domingo", "lang": "es_DO"})
        cls.admin = cls.env.user
        cls.admin.group_ids += cls.env.ref("base.group_system") + cls.env.ref(
            "account.group_account_manager"
        )
        common = {"tz": "America/Santo_Domingo", "lang": "es_DO"}
        cls.acc = new_test_user(
            cls.env,
            login="acc",
            name="Contadora",
            groups="base.group_user,account.group_account_manager",
            **common,
        )
        cls.billing = new_test_user(
            cls.env,
            login="billing",
            name="Facturación",
            groups="base.group_user,account.group_account_invoice",
            **common,
        )
        cls.p1 = cls.env["res.partner"].create(
            {
                "name": "Ana Pérez",
                "email": "ana@ejemplo.test",
                "vat": "199000082",
                "lang": "es_DO",
                "country_id": cls.env.ref("base.do").id,
            }
        )
        cls.p2 = cls.env["res.partner"].create(
            {
                "name": "Luis Gómez",
                "email": "luis@ejemplo.test",
                "lang": "es_DO",
                "country_id": cls.env.ref("base.do").id,
            }
        )
        cls.u1 = new_test_user(
            cls.env,
            login="u1",
            name="Ana Pérez",
            email="ana@ejemplo.test",
            password="u1u1u1u1",
            groups="base.group_portal",
            partner_id=cls.p1.id,
            **common,
        )
        cls.banco = cls.company_data["default_journal_bank"]
        cls.coin_btc = cls.env.ref("payment_btcpay_coins.payment_method_btcpay_btc")
        cls.coin_ln = cls.env.ref("payment_btcpay_coins.payment_method_btcpay_btc_ln")
        cls.coin_tron = cls.env.ref(
            "payment_btcpay_coins.payment_method_btcpay_usdt_tron"
        )
        cls.coin_eth = cls.env.ref(
            "payment_btcpay_coins.payment_method_btcpay_usdt_eth"
        )
        cls.coin_xmr = cls.env.ref("payment_btcpay_coins.payment_method_btcpay_xmr")
        cls.generic = cls.env.ref("payment_btcpayserver.payment_method_btcpayserver")
        cls.place = {
            code: cls.env.ref(f"payment_btcpay_coins.place_{code}")
            for code in (
                "shop",
                "quotation",
                "invoice",
                "link",
                "donation",
                "pos",
                "self_order",
                "contract",
            )
        }
        cls.b1 = cls._prepare_provider(
            "btcpayserver",
            update_values={
                "name": "BTCPay",
                "journal_id": cls.banco.id,
                "is_published": True,
            },
        )
        cls.b1.with_context(btcpay_skip_webhook_sync=True).write(
            {
                "btcpay_location": HOST,
                "btcpay_store_id": STORE,
                "btcpay_api_key": API_KEY,
                "btcpay_webhook_id": "WH1",
                "btcpay_webhook_secret": WEBHOOK_SECRET,
                "payment_method_ids": [
                    Command.set(
                        (cls.coin_btc | cls.coin_ln | cls.coin_tron | cls.coin_xmr).ids
                    )
                ],
                "btcpay_payment_window": 15,
                "btcpay_monitoring_hours": 24,
                "btcpay_speed_policy": "MediumSpeed",
                "btcpay_late_payment": "review",
                "btcpay_send_buyer_data": False,
                "btcpay_review_user_id": cls.acc.id,
            }
        )
        (cls.coin_btc | cls.coin_ln | cls.coin_tron | cls.coin_xmr).active = True
        cls.b1.journal_id.inbound_payment_method_line_ids.filtered(
            lambda line: line.payment_provider_id == cls.b1
        ).payment_account_id = cls.inbound_payment_method_line.payment_account_id
        # Every other provider of the company is disabled, as in the spec's data.
        cls.env["payment.provider"].search(
            [("id", "!=", cls.b1.id), ("company_id", "=", cls.c1.id)]
        ).state = "disabled"
        cls._set_snapshot(["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"])
        cls.product = cls.env["product.product"].create(
            {"name": "Servicio de prueba", "type": "service", "list_price": 2000.0}
        )
        cls.itbis = cls.env["account.tax"].create(
            {
                "name": "ITBIS 18 % (prueba)",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": cls.c1.id,
            }
        )
        cls.f1 = cls._post_invoice(cls.p1, 2000.0, taxes=cls.itbis)
        cls.f2 = cls._post_invoice(cls.p1, 100.0, currency=cls.usd)
        cls.f3 = cls._post_invoice(cls.p2, 500.0)
        cls.f4 = cls._post_invoice(cls.p1, 1180.0)
        cls.env["ir.config_parameter"].sudo().set_param(
            "account_payment.enable_portal_payment", True
        )

    def setUp(self):
        super().setUp()
        state = self.fake.save()
        self.addCleanup(self.fake.load, state)
        self.addCleanup(self._check_no_unexpected_call)
        self.fake.calls = []
        self.fake.unexpected = []

    def _check_no_unexpected_call(self):
        self.assertFalse(self.fake.unexpected, "the fake BTCPay got unforeseen calls")

    # === data helpers === #

    @classmethod
    def _set_snapshot(cls, method_ids, read_at=NOW):
        cls.b1.sudo().write(
            {
                "btcpay_store_method_codes": ",".join(method_ids),
                "btcpay_store_methods_read_at": fields.Datetime.to_datetime(read_at)
                if read_at
                else False,
            }
        )

    @classmethod
    def _post_invoice(cls, partner, price, currency=None, taxes=None):
        invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "invoice_date": "2026-12-01",
                "currency_id": (currency or cls.dop).id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "quantity": 1,
                            "price_unit": price,
                            "tax_ids": [Command.set(taxes.ids if taxes else [])],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    def availability(self, coin, provider=None):
        return (
            self.env["payment.btcpay.coin.availability"]
            .with_context(active_test=False)
            .search(
                [
                    ("provider_id", "=", (provider or self.b1).id),
                    ("payment_method_id", "=", coin.id),
                ]
            )
        )

    def remove_place(self, coin, code):
        self.availability(coin).place_ids -= self.place[code]


class BTCPayCoinsHttpCommon(BTCPayCoinsCommon, PaymentHttpCommon):
    """Portal pages, the checkout and the webhook, through HTTP."""

    def offered_coins(self, invoice, login="u1"):
        """The payment methods the portal page of ``invoice`` offers."""
        self.authenticate(login, login + login + login + login if login else None)
        response = self.url_open(invoice.get_portal_url())
        self.assertEqual(response.status_code, 200)
        context = self._get_payment_context(response)
        return self.env["payment.method"].browse(context["payment_method_ids"])

    def invoice_page(self, invoice, login="u1"):
        self.authenticate(login, login * 4)
        response = self.url_open(invoice.get_portal_url())
        self.assertEqual(response.status_code, 200)
        return response.text

    def create_tx(self, invoice, coin, login="u1", raw=False):
        """Create the transaction through the invoice's portal route, as the
        customer's browser does. Returns the processing values, or the whole
        JSON-RPC answer when ``raw``."""
        self.authenticate(login, login * 4)
        call = self._jsonrpc_raw if raw else self.make_jsonrpc_request
        return call(
            self._build_url(f"/invoice/transaction/{invoice.id}"),
            {
                "provider_id": self.b1.id,
                "payment_method_id": coin.id,
                "token_id": None,
                "amount": invoice.amount_residual,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": invoice.get_portal_url(),
                "access_token": invoice._portal_ensure_token(),
            },
        )

    def _jsonrpc_raw(self, url, params):
        response = self.opener.post(
            url,
            json={"id": 0, "jsonrpc": "2.0", "method": "call", "params": params},
            timeout=12,
        )
        return response.json()

    def checkout(self, processing_values):
        form = self._extract_values_from_html_form(
            processing_values["redirect_form_html"]
        )
        return self.url_open(
            form["action"], data=form["inputs"], method="POST", allow_redirects=False
        )

    def pay(self, invoice, coin):
        """The spec's ``pay(document, coin)``: create the transaction through
        the document's page route, then POST the checkout."""
        values = self.create_tx(invoice, coin)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        self.env.invalidate_all()
        return self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )

    def webhook_body(self, event, invoice_id, delivery="D1", original=None, **extra):
        original = original or delivery
        payload = {
            "deliveryId": delivery,
            "webhookId": "WH1",
            "originalDeliveryId": original,
            "isRedelivery": delivery != original,
            "type": event,
            "timestamp": NOW_TS,
            "storeId": STORE,
            "invoiceId": invoice_id,
            **extra,
        }
        return json.dumps(payload, separators=(",", ":")).encode()

    def post_webhook(self, body, signature=None):
        self.logout()
        response = self.url_open(
            "/payment/btcpay/webhook",
            data=body,
            headers={
                "Content-Type": "application/json",
                "BTCPay-Sig": signature or sign(body),
            },
            method="POST",
        )
        self.env.invalidate_all()
        return response

    def W(self, event, invoice_id, delivery=None, original=None, **extra):
        """The spec's webhook helper ``W(type, invoice, delivery, original)``."""
        if delivery is None:
            self._deliveries = getattr(self, "_deliveries", 0) + 1
            delivery = f"D{self._deliveries}"
        response = self.post_webhook(
            self.webhook_body(event, invoice_id, delivery, original, **extra)
        )
        self.assertEqual(response.status_code, 200, response.text[:300])
        return response

    def settle(self, tx, method="BTC-CHAIN", paid="0.00040000", **invoice_values):
        """BTCPay settles the invoice of ``tx`` and notifies."""
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: paid}
        values = {
            "status": "Settled",
            "additionalStatus": "None",
            "paidAmount": self.fake.invoices[invoice_id]["amount"],
        }
        values.update(invoice_values)
        self.fake.set_invoice(invoice_id, **values)
        return self.W("InvoiceSettled", invoice_id)

    def processing(self, tx, method="BTC-CHAIN", paid="0.00040000"):
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: paid}
        self.fake.set_invoice(
            invoice_id,
            status="Processing",
            additionalStatus="None",
            paidAmount=self.fake.invoices[invoice_id]["amount"],
        )
        return self.W("InvoiceProcessing", invoice_id)

    def reviews(self, tx):
        return self.env["payment.btcpay.review"].search(
            [("transaction_id", "=", tx.id)]
        )
