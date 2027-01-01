# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""The data of the spec's section 15.1, with the fake BTCPay extended by the
calls of the connection test (health, server info, store, webhook)."""

import copy
from types import SimpleNamespace
from unittest.mock import patch

import requests
from freezegun import freeze_time

from odoo.tests import new_test_user

from odoo.addons.payment_btcpay_coins.tests.common import (
    STORE,
    BTCPayCoinsCommon,
    BTCPayCoinsHttpCommon,
    FakeBTCPay,
    FakeResponse,
)
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    WEBHOOK_EVENTS,
)

PUBLIC_URL = "https://erp.ejemplo.test"
CHOSEN_AT = "2026-12-01 11:00:00"


class SetupFake(FakeBTCPay):
    """FakeBTCPay plus the answers of section 15.1 used by the connection
    test. ``down`` makes every call fail as if the server did not answer."""

    def __init__(self):
        super().__init__()
        self.down = False
        self.health = {"synchronized": True}
        self.server_info = {
            "version": "2.5.1",
            "fullySynched": True,
            "supportedPaymentMethods": [
                "BTC-CHAIN",
                "BTC-LN",
                "BTC-LNURL",
                "USDT-TRON",
                "XMR-CHAIN",
            ],
            "syncStatus": [
                {"paymentMethodId": "BTC-CHAIN", "available": True},
                {"paymentMethodId": "XMR-CHAIN", "available": True},
            ],
        }
        self.store = {
            "id": STORE,
            "name": "Tienda Demo",
            "networkFeeMode": "MultiplePaymentsOnly",
            "paymentTolerance": 0,
            "speedPolicy": "MediumSpeed",
            "invoiceExpiration": 900,
            "monitoringExpiration": 86400,
        }
        self.key_permissions = None  # None: the six permissions, scoped
        self.webhook = {
            "id": "WH1",
            "enabled": True,
            "url": f"{PUBLIC_URL}/payment/btcpay/webhook",
            "authorizedEvents": {
                "everything": False,
                "specificEvents": list(WEBHOOK_EVENTS),
            },
        }

    _STATE = FakeBTCPay._STATE + (
        "down",
        "health",
        "server_info",
        "store",
        "webhook",
        "key_permissions",
    )

    def request(self, method, url, headers=None, json=None, timeout=None):
        if self.down:
            assert timeout, "every Greenfield request must have a timeout"
            self.calls.append(
                {
                    "method": method,
                    "url": url,
                    "headers": dict(headers or {}),
                    "json": json,
                }
            )
            raise requests.exceptions.ConnectionError(
                "Failed to establish a new connection"
            )
        return super().request(method, url, headers=headers, json=json, timeout=timeout)

    def _route(self, method, path, query, body):
        if method == "GET":
            if path == "/api-keys/current" and self.key_permissions is not None:
                return FakeResponse(
                    200, {"label": "Clave", "permissions": list(self.key_permissions)}
                )
            if path == "/health":
                return FakeResponse(200, copy.deepcopy(self.health))
            if path == "/server/info":
                return FakeResponse(200, copy.deepcopy(self.server_info))
            if path == f"/stores/{STORE}":
                return FakeResponse(200, copy.deepcopy(self.store))
            if path == f"/stores/{STORE}/webhooks/WH1":
                return FakeResponse(200, copy.deepcopy(self.webhook))
        return super()._route(method, path, query, body)


class SetupMixin:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = SetupFake()
        cls.startClassPatcher(
            patch(
                "odoo.addons.payment_btcpayserver.models.libs.greenfield_client"
                ".requests",
                SimpleNamespace(
                    request=cls.fake.request, exceptions=requests.exceptions
                ),
            )
        )
        cls.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_setup"], ["es_DO"], overwrite=True
        )
        cls.Choice = cls.env["payment.btcpay.policy.choice"]
        cls.u2 = new_test_user(
            cls.env,
            login="u2",
            name="Luis Gómez",
            email="luis@ejemplo.test",
            password="u2u2u2u2",
            groups="base.group_portal",
            partner_id=cls.p2.id,
            tz="America/Santo_Domingo",
            lang="es_DO",
        )

    def choose(self, policy, option, amount=0.0, user=None, company=None):
        values = {"policy": policy, "option": option, "threshold_amount": amount}
        if company:
            values["company_id"] = company.id
        return (
            self.Choice.with_user(user or self.admin)
            .with_context(lang="es_DO")
            .create(values)
        )

    def with_choices(
        self,
        identification="none",
        notice="show",
        refund="document_amount",
        fee="btcpay",
        amount=0.0,
    ):
        """The spec's "with choices": all four made by admin at 11:00."""
        with freeze_time(CHOSEN_AT):
            self.choose("crypto_identification", identification, amount)
            self.choose("crypto_notice", notice)
            self.choose("refund_basis", refund)
            self.choose("network_fee", fee)
        self.b1.invalidate_recordset()

    def es(self, record):
        return record.with_user(self.admin).with_context(lang="es_DO")

    def run_connection_test(self):
        self.es(self.b1).action_btcpay_run_connection_test()
        self.b1.invalidate_recordset()
        return {
            row.check: (row.result, row.message or "")
            for row in self.b1.btcpay_check_ids
        }


class BTCPaySetupCommon(SetupMixin, BTCPayCoinsCommon):
    pass


class BTCPaySetupHttpCommon(SetupMixin, BTCPayCoinsHttpCommon):
    def page(self, invoice, login="u1"):
        """The portal page of ``invoice``, as ``login`` or as a visitor with
        the invoice's link; NO-BREAK SPACEs read as spaces."""
        if login:
            self.authenticate(login, login * 4)
        else:
            self.authenticate(None, None)
        response = self.url_open(invoice.get_portal_url())
        self.assertEqual(response.status_code, 200)
        return response.text.replace("\xa0", " ").replace("&nbsp;", " ")
