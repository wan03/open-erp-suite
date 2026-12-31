# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Shared set-up of the BTCPay tests.

BTCPay is never reached: ``FakeBTCPayServer`` answers the Greenfield API calls
of ``GreenfieldClient`` (the same paths, methods, bodies and status codes as
the Greenfield API), in memory. Store ids, keys and secrets are fictional.
"""

import copy
import hashlib
import hmac
import itertools
import json
from types import SimpleNamespace
from unittest.mock import patch

import requests

from odoo.addons.payment.tests.common import PaymentCommon
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    GreenfieldClient,
)

FAKE_HOST = "https://btcpay.example.test"
STORE_ID = "StoreFakeA1"
API_KEY = "fake-api-key-ABCDEF0123456789"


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


class FakeBTCPayServer:
    """In-memory BTCPay Server speaking the subset of the Greenfield API the
    module uses. Several stores and API keys can live on one fake server."""

    def __init__(self, host=FAKE_HOST):
        self.host = host
        self.api_keys = {}
        self.stores = {}
        self.invoices = {}
        self.webhooks = {}
        self.pull_payments = {}
        self.payment_methods = {}
        self.calls = []
        self.unreachable = False
        self.failures = {}
        self._ids = itertools.count(1)

    # === set-up helpers === #

    def add_store(self, store_id, name, api_key, permissions=None, scoped=True):
        self.stores[store_id] = {"id": store_id, "name": name}
        perms = (
            GreenfieldClient.REQUIRED_PERMISSIONS
            if permissions is None
            else permissions
        )
        self.api_keys[api_key] = {
            "label": f"Key of {name}",
            "permissions": [f"{p}:{store_id}" if scoped else p for p in perms],
        }
        self.payment_methods[store_id] = [
            {"paymentMethodId": "BTC-CHAIN", "enabled": True},
            {"paymentMethodId": "BTC-LN", "enabled": True},
            {"paymentMethodId": "BTC-LNURL", "enabled": True},
            {"paymentMethodId": "LTC-CHAIN", "enabled": True},
            {"paymentMethodId": "XMR-CHAIN", "enabled": False},
        ]

    _STATE = (
        "api_keys",
        "stores",
        "invoices",
        "webhooks",
        "pull_payments",
        "payment_methods",
        "unreachable",
        "failures",
    )

    def save(self):
        return copy.deepcopy({name: getattr(self, name) for name in self._STATE})

    def load(self, state):
        for name, value in state.items():
            setattr(self, name, value)
        self.calls = []

    def set_invoice(self, invoice_id, **values):
        self.invoices[invoice_id].update(values)
        return self.invoices[invoice_id]

    def calls_to(self, method, fragment):
        return [c for c in self.calls if c[0] == method and fragment in c[1]]

    # === transport === #

    def request(self, method, url, headers=None, json=None, timeout=None):
        assert timeout, "every Greenfield request must have a timeout"
        self.calls.append((method, url, json))
        if self.unreachable or not url.startswith(f"{self.host}/api/v1/"):
            raise requests.exceptions.ConnectionError("connection refused")
        path = url[len(f"{self.host}/api/v1") :]
        for (f_method, fragment), status in self.failures.items():
            if f_method == method and fragment in path:
                return FakeResponse(status, {"code": "error", "message": "Failure"})
        token = (headers or {}).get("Authorization", "").removeprefix("token ")
        key = self.api_keys.get(token)
        if not key:
            return FakeResponse(401, {"code": "unauthenticated", "message": "No key"})
        if path == "/api-keys/current":
            return FakeResponse(200, dict(key, apiKey=token))
        parts = path.strip("/").split("/")
        store_id = parts[1] if len(parts) > 1 and parts[0] == "stores" else None
        if store_id not in self.stores:
            return FakeResponse(404, {"code": "store-not-found", "message": "Store"})
        if not any(
            p.endswith(f":{store_id}") or ":" not in p for p in key["permissions"]
        ):
            return FakeResponse(403, {"code": "forbidden", "message": "Forbidden"})
        rest = parts[2:]
        return self._route(method, store_id, rest, json)

    def _route(self, method, store_id, rest, body):  # noqa: C901
        if not rest and method == "GET":
            return FakeResponse(200, self.stores[store_id])
        if rest == ["payment-methods"] and method == "GET":
            return FakeResponse(200, self.payment_methods[store_id])
        if rest == ["invoices"] and method == "POST":
            invoice_id = f"Inv{next(self._ids):04d}"
            invoice = {
                "id": invoice_id,
                "storeId": store_id,
                "amount": body["amount"],
                "currency": body["currency"],
                "metadata": body.get("metadata") or {},
                "checkout": body.get("checkout") or {},
                "status": "New",
                "additionalStatus": "None",
                "checkoutLink": f"{self.host}/i/{invoice_id}",
            }
            self.invoices[invoice_id] = invoice
            return FakeResponse(200, invoice)
        if rest[:1] == ["invoices"] and len(rest) >= 2:
            invoice = self.invoices.get(rest[1])
            if not invoice or invoice["storeId"] != store_id:
                return FakeResponse(404, {"code": "invoice-not-found", "message": "No"})
            if len(rest) == 2 and method == "GET":
                return FakeResponse(200, invoice)
            if rest[2:] == ["refund"] and method == "POST":
                pp_id = f"PP{next(self._ids):04d}"
                pull_payment = {
                    "id": pp_id,
                    "invoiceId": invoice["id"],
                    "request": body,
                    "viewLink": f"{self.host}/pull-payments/{pp_id}",
                }
                self.pull_payments[pp_id] = pull_payment
                return FakeResponse(200, pull_payment)
        if rest == ["webhooks"] and method == "POST":
            hook_id = f"Hook{next(self._ids):04d}"
            hook = {
                "id": hook_id,
                "storeId": store_id,
                "url": body["url"],
                "authorizedEvents": body.get("authorizedEvents"),
                "secret": f"fake-secret-{hook_id}",
            }
            self.webhooks[hook_id] = hook
            return FakeResponse(200, hook)
        if rest[:1] == ["webhooks"] and len(rest) == 2:
            hook = self.webhooks.get(rest[1])
            if not hook or hook["storeId"] != store_id:
                return FakeResponse(404, {"code": "webhook-not-found", "message": "No"})
            if method == "GET":
                return FakeResponse(
                    200, {k: v for k, v in hook.items() if k != "secret"}
                )
            if method == "DELETE":
                del self.webhooks[rest[1]]
                return FakeResponse(200)
        return FakeResponse(404, {"code": "not-found", "message": "Unknown route"})


def sign(body, secret):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class BTCPayCommon(PaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = FakeBTCPayServer()
        cls.fake.add_store(STORE_ID, "Tienda de Prueba", API_KEY)
        cls.startClassPatcher(
            patch(
                "odoo.addons.payment_btcpayserver.models.libs.greenfield_client"
                ".requests",
                SimpleNamespace(
                    request=cls.fake.request, exceptions=requests.exceptions
                ),
            )
        )
        cls.btcpay = cls._prepare_provider(
            "btcpayserver",
            update_values={
                "btcpay_location": FAKE_HOST,
                "btcpay_api_key": API_KEY,
                "btcpay_store_id": STORE_ID,
            },
        )
        cls.provider = cls.btcpay
        cls.currency = cls.currency_euro
        cls.payment_methods = cls.btcpay.payment_method_ids
        cls.payment_method = cls.payment_methods[:1]
        cls.payment_method_id = cls.payment_method.id
        cls.payment_method_code = cls.payment_method.code

    def setUp(self):
        super().setUp()
        state = self.fake.save()
        self.addCleanup(self.fake.load, state)
        self.fake.calls = []

    @classmethod
    def _create_company_with_bank(cls, name):
        """A second company as in real use, with a bank journal: OCA's
        account_payment_base_oca refuses a provider without a journal."""
        company = cls.env["res.company"].create({"name": name})
        cls.env["account.journal"].with_company(company).create(
            {
                "name": f"Banco {name}",
                "type": "bank",
                "code": "BNKB",
                "company_id": company.id,
            }
        )
        return company

    @classmethod
    def _btcpay_provider_for(cls, company, store_id, api_key, store_name="Otra"):
        """A second BTCPay provider, for ``company``, connected to ``store_id``."""
        if store_id not in cls.fake.stores:
            cls.fake.add_store(store_id, store_name, api_key)
        else:
            cls.fake.api_keys[api_key] = cls.fake.api_keys[cls.btcpay.btcpay_api_key]
        return cls.btcpay.copy(
            {
                "name": f"BTCPay {company.name}",
                "company_id": company.id,
                "state": "test",
                "btcpay_location": FAKE_HOST,
                "btcpay_api_key": api_key,
                "btcpay_store_id": store_id,
            }
        )

    def _create_btcpay_invoice(self, tx):
        """Create the BTCPay invoice of ``tx`` as the checkout does."""
        invoice = self.fake._route(
            "POST",
            tx.provider_id.btcpay_store_id,
            ["invoices"],
            {
                "amount": str(tx.amount),
                "currency": tx.currency_id.name,
                "metadata": {"orderId": tx.reference},
            },
        ).json()
        tx.write(
            {"btcpay_invoiceId": invoice["id"], "provider_reference": invoice["id"]}
        )
        return invoice

    def _webhook_body(self, invoice_id, event="InvoiceSettled", provider=None, **extra):
        provider = provider or self.btcpay
        payload = {
            "deliveryId": "Del1",
            "webhookId": provider.btcpay_webhook_id,
            "isRedelivery": False,
            "type": event,
            "timestamp": 1767225600,
            "storeId": provider.btcpay_store_id,
            "invoiceId": invoice_id,
            **extra,
        }
        return json.dumps(payload).encode()
