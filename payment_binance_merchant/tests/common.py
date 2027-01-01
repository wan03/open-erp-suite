# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Shared fixtures of the spec's acceptance tests, all fictional, and the fake
Binance that stands in for Binance's API. Tests never call Binance."""

import base64
import json
import time
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from odoo import Command, fields
from odoo.tools.misc import mute_logger

from odoo.addons.payment.tests.common import PaymentCommon

SECRET = "k3vq9xw2mzt7rbn4ydh8csj5pfla6ge0uoi1qwertyzxcvbnmasdfghjklpoiuyt"
API_KEY = "PUBKEYFICTICIA0000000000000000001"
SERIAL = "A1B2C3D4E5F60718293A4B5C6D7E8F90"
BASE_URL = "https://tienda.example.do"
PREPAY_ID = "390000000000000017"
CHECKOUT_URL = "https://pay.binance.com/en/checkout/ficticio01"
# The warnings these tests provoke on purpose (rejected webhooks, timeouts...).
QUIET_LOGGERS = (
    "odoo.addons.payment_binance_merchant.controllers.main",
    "odoo.addons.payment_binance_merchant.models.payment_provider",
    "odoo.addons.payment_binance_merchant.models.payment_transaction",
)
HTTP_PATCH = (
    "odoo.addons.payment_binance_merchant.models.payment_provider.requests.post"
)

# Appendix B public key: verifies the W vectors; its private half is gone.
APPENDIX_B_PEM = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAnbFKiVpTBBsD0Uce09E4
IY7TUmeeW1REFiyILSJ8EpZEqaKGC8oDNpu7ASj1hBQRzflgAd4sg8KAlGbebHPf
xEkUqRwXhRgxsoKDVr86/NEl2ER4taCtx05MO6u/I4MSlCSJTxHg+uz3EG5vU5y/
GWEAufcYJDaO9LwC5MfMRz0tCq9keY4VYYSrMElVuVUSpDA0CGtepcjVkRkgjNfY
mXnNwInk4hiPbGgalkNTQnJRmY7IsQ0m53IfATLti+Bd391uP8Xh8ukjDn+ELBug
cQlXB7FKsoZyCbnp7Y23pTg78WU0D838ProdDsMJ1zzRi1gkb9YtbRo5vCXBVbWX
6QIDAQAB
-----END PUBLIC KEY-----
"""

# Appendix B, H1-H4 (timestamp, nonce, body, signature).
H1 = (
    "1798700000000",
    "AbCdEfGhIjKlMnOpQrStUvWxYzAbCdEf",
    '{"env":{"terminalType":"WEB"},"merchantTradeNo":"OES1S00042Z17",'
    '"fiatAmount":1180.00,"fiatCurrency":"DOP",'
    '"description":"Panadería Ficticia del Caribe: S00042",'
    '"goodsDetails":[{"goodsType":"01","goodsCategory":"Z000",'
    '"referenceGoodsId":"S00042","goodsName":"Pedido S00042"}],'
    '"returnUrl":"https://tienda.example.do/payment/binance_merchant/return'
    '?ref=OES1S00042Z17",'
    '"cancelUrl":"https://tienda.example.do/payment/binance_merchant/return'
    '?ref=OES1S00042Z17",'
    '"passThroughInfo":"S00042",'
    '"webhookUrl":"https://tienda.example.do/payment/binance_merchant/webhook"}',
    "F9006753B19FE789BE25DADE91B8E54A5A38FB7A128705D11D16EDD12263F45F"
    "90F24295EFAECCF28D2CB249BCFAF2C369A350D02CAA0C9757EE7BCBFEAEA8C5",
)
H2 = (
    "1798700060000",
    "ZyXwVuTsRqPoNmLkJiHgFeDcBaZyXwVu",
    '{"merchantTradeNo":"OES1S00042Z17"}',
    "B36439D68ACAECD98AE64081334EE145C70B9F1A39E527CAFEE1AE219D434EC9"
    "0EE005F6887EAC650D26370019AA79D9AC03CB72D75D937D40B26E886677F03B",
)
H3 = (
    "1798700120000",
    "QwErTyUiOpAsDfGhJkLzXcVbNmQwErTy",
    "{}",
    "FB0C5DCBD78032AF027122F351F46E3199E425268948628542DFE58DAFB56D05"
    "DF7DF0DABE1B15F29EA4EDCF08CD380C56E621B18095EE3283856EA61BEB59E1",
)
H4 = (
    "1798700600000",
    "LkJhGfDsAzXcVbNmQwErTyUiOpLkJhGf",
    '{"refundRequestId":"OES1R21","prepayId":"390000000000000017",'
    '"refundAmount":4.79674796,"refundReason":"Reembolso R-S00042",'
    '"webhookUrl":"https://tienda.example.do/payment/binance_merchant/webhook"}',
    "0CE9B6608A8C8430EFDFBC17ECA5EAE3E0EE29FE058DB2A5384DEA8F194EFEFE"
    "538BD1D3DE9D277192DC97454E334313E3F38D1F30271FA7765E6EDAAE7559FE",
)

# Appendix B, W1-W3 (timestamp, nonce, body, signature).
W1 = (
    "1798700300000",
    "MnBvCxZlKjHgFdSaPoIuYtReWqMnBvCx",
    r'{"bizType":"PAY","data":"{\"merchantTradeNo\":\"OES1S00042Z17\",'
    r"\"productType\":\"Others\",\"productName\":\"Pedido S00042\","
    r"\"transactTime\":1798700290000,\"tradeType\":\"WEB\","
    r"\"totalFee\":19.18699187,\"currency\":\"USDT\","
    r"\"transactionId\":\"M_P_900000000000000001\","
    r"\"openUserId\":\"f1c2a3b4c5d6e7f8a9b0c1d2e3f4a5b6\","
    r"\"commission\":0.19186992,\"paymentInfo\":{\"payMethod\":\"funding\","
    r"\"paymentInstructions\":[{\"currency\":\"USDT\",\"amount\":19.18699187,"
    r'\"price\":1}],\"channel\":\"DEFAULT\"}}","bizIdStr":"390000000000000017",'
    r'"bizId":390000000000000017,"bizStatus":"PAY_SUCCESS"}',
    "IQby0hCJjZ7DLiJxhxjLt3qI3XpDSuIgIcuFH8whcJH7KA02GJClrjub4Z+27KocTn27RII6"
    "G2We8U5qpfjb1Ciu1Rde/fMeYiJt+N6D1Lubtjeym+w2JKqM/bXcfrZTKDvkwbkek5sp+SQd"
    "ViJnvqqAiusG3lxfxyFHyxfLVzL7k29BVSsKUUhxNTDc1B0qXY9FTZSaDXmNy+mb5cFlLRSP"
    "x8nf2UrXm0iT57AngRA2jp324cRXz4VSBtBd2f4I1C8ssFxaPMxrHUVywcWhVOvShyKF73vV"
    "f1T9X6czANXVXxhlmw2PG9MsO84jg2Airx4LEEDewKf2c1KBdDOk1g==",
)
W2 = (
    "1798700400000",
    "PlOkMiJnUhBygVtFcRdXeSzWaQpLoKmI",
    r'{"bizType":"PAY","data":"{\"merchantTradeNo\":\"OES1S00043Z18\",'
    r"\"productType\":\"Others\",\"productName\":\"Pedido S00043\","
    r"\"transactTime\":1798700390000,\"tradeType\":\"WEB\","
    r"\"totalFee\":8.50000000,\"currency\":\"USDT\",\"commission\":0}"
    r'","bizIdStr":"390000000000000018","bizId":390000000000000018,'
    r'"bizStatus":"PAY_CLOSED"}',
    "aO17XZqJVA5qC7vlJJRSpFZEFvMngGdQ9eFgsez8IyoaaXDOvY220yxGh+AwF76ozMNA4pIq"
    "hYZO3MUwbIqOuLtMHmYSjHRLl9VzXpvPTqMcLhPtIM33PoPFB00Nf/wKmEi7+MAIVbNtD+C1"
    "R4gJEl/vUvRovVjlWS0nNtsedzDB45UOAf9e0hYp3QTODgA1K37cLkeFNVf4mSpswrXN30nn"
    "Jz4N+7Mv0EvDoO7kUWM/PI/yP+YFACEbx7Dxdod9UlXdjoDnr88ROU4d4w+6ueD6lcZSbtp8"
    "ox3byoRKveedy0H85CXw8F3IC3Cqt1/TF/5N6Rfbbl6P3qDx36yskw==",
)
W3 = (
    "1798700500000",
    "QaZwSxEdCrFvTgByHnUjMiKoLpQaZwSx",
    r'{"bizType":"PAY_REFUND","data":"{\"merchantTradeNo\":\"OES1S00042Z17\",'
    r"\"totalFee\":19.18699187,\"transactTime\":1798700490000,"
    r"\"refundInfo\":{\"orderAmount\":\"19.18699187\","
    r"\"duplicateRequest\":\"N\","
    r"\"payerOpenId\":\"0a1b2c3d4e5f60718293a4b5c6d7e8f9\","
    r"\"prepayId\":\"390000000000000017\",\"refundRequestId\":\"OES1R21\","
    r"\"refundedAmount\":\"4.79674796\",\"remainingAttempts\":9,"
    r"\"refundAmount\":\"4.79674796\"},\"currency\":\"USDT\",\"commission\":0,"
    r"\"openUserId\":\"f1c2a3b4c5d6e7f8a9b0c1d2e3f4a5b6\","
    r"\"productType\":\"Others\",\"productName\":\"Pedido S00042\","
    r'\"tradeType\":\"WEB\"}","bizIdStr":"390000000000000017",'
    r'"bizId":390000000000000017,"bizStatus":"REFUND_SUCCESS"}',
    "eGOYtNm0jcocXeZ7gt3BrWAUCOecv27WVMWZaepjPJHnZhMl1K9bM50C2C8bjMCIr/r7Kh8x"
    "nh89SoqmXXRoo1Ub8LzQf9L3VpdZnh+BOTMJ7cPVx13BDwxNc9K+svuIsN3nC1lBObkErKh0"
    "XtB1D85XlxU8MAmxTRLH26YVmC30CCsJTYFahb2vbXLhl7WFDwQ+AvNtqEIAatrX1xMklw5I"
    "3nr6RUNbZ0zeP2W7hDyZsj7LeVuC8btU1B0MwexlV1gMhil2M6ESUctMb7rFnaab1D6MBesP"
    "kCmibTfPD39KTczlHnlwNZ+FfvzFLOvWzm7iEwEvDuXtakxHv3I3dw==",
)


def ok(data):
    """A Binance answer with status SUCCESS."""
    return 200, {"status": "SUCCESS", "code": "000000", "data": data}


def fail(code, message="Fictitious error"):
    """A Binance answer with status FAIL and the given code."""
    return 200, {"status": "FAIL", "code": code, "errorMessage": message}


class FakeBinance:
    """Answers like Binance's published API (Appendix A) and records every call.

    ``answers`` maps an endpoint path to a list of answers used in turn; the last
    one repeats. An answer is ``(http_status, payload)``, an exception to raise,
    or a callable taking the parsed body and returning one of those.
    """

    def __init__(self):
        self.calls = []
        self.answers = {}

    def set(self, endpoint, *answers):
        self.answers[endpoint] = list(answers)

    def calls_to(self, endpoint):
        return [call for call in self.calls if call["endpoint"] == endpoint]

    def __call__(self, url, data=None, headers=None, timeout=None, **kwargs):
        endpoint = urlparse(url).path
        body = data if isinstance(data, bytes) else (data or "").encode()
        self.calls.append(
            {
                "url": url,
                "endpoint": endpoint,
                "body": body,
                "json": json.loads(body) if body else None,
                "headers": dict(headers or {}),
                "timeout": timeout,
            }
        )
        queue = self.answers.get(endpoint)
        if not queue:
            raise AssertionError(f"Fake Binance has no answer for {endpoint}")
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if callable(answer) and not isinstance(answer, type):
            answer = answer(json.loads(body) if body else None)
        if isinstance(answer, Exception):
            raise answer
        status, payload = answer
        response = requests.Response()
        response.status_code = status
        response.url = url
        response.reason = "OK" if status == 200 else "Error"
        response._content = (
            payload if isinstance(payload, str) else json.dumps(payload)
        ).encode()
        response.headers["Content-Type"] = "application/json"
        return response


class BinanceCommon(PaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("web.base.url", BASE_URL)
        cls.currency_dop = cls._enable_currency("DOP")
        cls.country_do = cls.env.ref("base.do")
        cls.company_do = cls.env["res.company"].create(
            {
                "name": "Panadería Ficticia del Caribe",
                "country_id": cls.country_do.id,
                "currency_id": cls.currency_dop.id,
            }
        )
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Ana Ficticia Pérez",
                "email": "ana@example.do",
                "country_id": cls.country_do.id,
                "company_id": cls.company_do.id,
            }
        )
        template = cls.env.ref(
            "payment_binance_merchant.payment_provider_binance_merchant"
        )
        cls.binance = template.copy({"company_id": cls.company_do.id})
        cls.binance.write(
            {
                "binance_api_key": API_KEY,
                "binance_secret_key": SECRET,
                "binance_trade_prefix": "OES1",
                "state": "test",
                "is_published": True,
            }
        )
        cls.pm_binance = cls.env.ref(
            "payment_binance_merchant.payment_method_binance_merchant"
        )
        cls.provider = cls.binance
        cls.payment_method = cls.pm_binance
        cls.payment_method_id = cls.pm_binance.id
        cls.currency = cls.currency_dop
        cls.partner = cls.customer
        cls.company = cls.company_do
        cls.amount = 1180.0
        cls.reference = "S00042"
        cls.webhook_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.webhook_pem = (
            cls.webhook_key.public_key()
            .public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode()
        )
        cls.binance.sudo().write(
            {
                "binance_cert_new": {SERIAL: cls.webhook_pem},
                "binance_cert_refreshed_at": fields.Datetime.now(),
            }
        )

    def setUp(self):
        super().setUp()
        self.fake = FakeBinance()
        self.fake.set(
            "/binancepay/openapi/v3/order", lambda body: self.create_order_answer()
        )
        self.fake.set("/binancepay/openapi/order/close", ok(True))
        self.startPatcher(patch(HTTP_PATCH, new=self.fake))

    def quiet(self):
        """Mute the module's expected warnings for the rest of the test."""
        muter = mute_logger(*QUIET_LOGGERS)
        muter.__enter__()
        self.addCleanup(muter.__exit__)

    # Fake answers ---------------------------------------------------------

    def create_order_answer(self, **overrides):
        data = {
            "prepayId": PREPAY_ID,
            "terminalType": "WEB",
            "expireTime": int(time.time() * 1000) + 3600000,
            "qrcodeLink": "https://public.bnbstatic.com/static/payment/ficticio01.jpg",
            "qrContent": "https://app.binance.com/qr/dplkficticio01",
            "checkoutUrl": CHECKOUT_URL,
            "deeplink": "bnc://app.binance.com/payment/secpay?tempToken=FICTICIO",
            "universalUrl": "https://app.binance.com/payment/secpay?linkToken=FICTICIO",
            "currency": "USDT",
            "totalFee": "19.18699187",
            "fiatCurrency": "DOP",
            "fiatAmount": "1180",
        }
        data.update(overrides)
        return ok(data)

    def query_answer(
        self, tx, status, amount="19.18699187", currency="USDT", prepay=PREPAY_ID
    ):
        return ok(
            {
                "merchantId": 98765432,
                "prepayId": prepay,
                "transactionId": "M_P_900000000000000001",
                "merchantTradeNo": tx.binance_trade_no,
                "status": status,
                "currency": currency,
                "orderAmount": amount,
                "openUserId": "f1c2a3b4c5d6e7f8a9b0c1d2e3f4a5b6",
                "passThroughInfo": tx.reference,
                "transactTime": 1798700290000,
                "createTime": 1798700000000,
                "commission": "0.19186992",
                "paymentInfo": {
                    "payerId": 1234,
                    "payMethod": "funding",
                    "paymentInstructions": [
                        {"currency": "USDT", "amount": amount, "price": "1"}
                    ],
                    "channel": "DEFAULT",
                },
            }
        )

    # Refunds (S2) ---------------------------------------------------------

    def refund_answer(
        self,
        status="REFUNDED",
        attempts=9,
        refunded=None,
        amount=None,
        refund_id=41000000000000001,
        duplicate="N",
    ):
        """A Refund (or Query Refund) answer echoing the request it got."""

        def answer(body):
            asked = (body or {}).get("refundAmount")
            return ok(
                {
                    "refundId": refund_id,
                    "refundRequestId": body["refundRequestId"],
                    "prepayId": PREPAY_ID,
                    "orderAmount": "19.18699187",
                    "refundedAmount": refunded if refunded is not None else asked,
                    "refundAmount": amount if amount is not None else asked,
                    "refundedCommission": "0",
                    "refundCommission": "0.01",
                    "remainingAttempts": attempts,
                    "payerOpenId": "0a1b2c3d4e5f60718293a4b5c6d7e8f9",
                    "refundStatus": status,
                    "duplicateRequest": duplicate,
                }
            )

        return answer

    def refund(self, tx, amount):
        tx.action_refund(amount_to_refund=amount)
        return tx.child_transaction_ids.sorted("id")[-1:]

    def refund_body(self, tx, child, status="REFUND_SUCCESS", **changes):
        """A W3-shaped refund webhook body for ``child`` (the real ids)."""
        body = W3[2].replace("OES1S00042Z17", tx.binance_trade_no)
        body = body.replace("OES1R21", child.binance_refund_request_id or "OES1R21")
        if status != "REFUND_SUCCESS":
            body = body.replace(
                '"bizStatus":"REFUND_SUCCESS"', f'"bizStatus":"{status}"'
            )
        for old, new in changes.items():
            body = body.replace(old, new)
        return body

    def refund_payload(self, tx, child, status="REFUND_SUCCESS", **changes):
        """The parsed form of ``refund_body``, as the route hands it on."""
        from ..utils import loads

        return loads(self.refund_body(tx, child, status, **changes))

    # Transactions ---------------------------------------------------------

    def make_tx(self, reference="S00042", amount=1180.0, currency=None, **values):
        return self._create_transaction(
            "redirect",
            reference=reference,
            amount=amount,
            currency_id=(currency or self.currency_dop).id,
            **values,
        )

    def pay(self, reference="S00042", amount=1180.0, currency=None, **values):
        """Create a transaction and the Binance order, as the payment form does."""
        tx = self.make_tx(reference, amount, currency, **values)
        tx._get_processing_values()
        return tx

    def make_paid_tx(self, reference="S00042"):
        """A done transaction paid through a PAY_SUCCESS webhook (test 10)."""
        tx = self.pay(reference)
        tx._binance_handle_notification(self.webhook_payload(tx))
        self.assertEqual(tx.state, "done")
        return tx

    def age(self, records, **delta):
        """Move the creation date of transactions into the past."""
        when = fields.Datetime.now() - timedelta(**delta)
        self.env.cr.execute(
            "UPDATE payment_transaction SET create_date = %s WHERE id IN %s",
            (when, tuple(records.ids)),
        )
        records.invalidate_recordset(["create_date"])

    # Webhooks -------------------------------------------------------------

    def webhook_body(self, tx=None, status="PAY_SUCCESS", **changes):
        """A W1-shaped body for ``tx`` (its real trade number)."""
        body = W1[2]
        if tx is not None:
            body = body.replace("OES1S00042Z17", tx.binance_trade_no)
        if status != "PAY_SUCCESS":
            body = body.replace('"bizStatus":"PAY_SUCCESS"', f'"bizStatus":"{status}"')
        for old, new in changes.items():
            body = body.replace(old, new)
        return body

    def webhook_payload(self, tx, status="PAY_SUCCESS", **changes):
        """The parsed form of a W1-shaped webhook, as the route hands it on."""
        from ..utils import loads

        return loads(self.webhook_body(tx, status, **changes))

    def sign(self, body, timestamp="1798700300000", nonce=None, key=None):
        nonce = nonce or "MnBvCxZlKjHgFdSaPoIuYtReWqMnBvCx"
        payload = f"{timestamp}\n{nonce}\n{body}\n".encode()
        signature = (key or self.webhook_key).sign(
            payload, padding.PKCS1v15(), hashes.SHA256()
        )
        return base64.b64encode(signature).decode()

    def webhook_headers(
        self,
        body,
        signature=None,
        serial=SERIAL,
        timestamp="1798700300000",
        nonce="MnBvCxZlKjHgFdSaPoIuYtReWqMnBvCx",
        old=False,
    ):
        signature = signature or self.sign(body, timestamp, nonce)
        headers = {
            "Content-Type": "application/json",
            "BinancePay-Timestamp": timestamp,
            "BinancePay-Nonce": nonce,
        }
        if old:
            headers["BinancePay-Signature"] = signature
            headers["BinancePay-Certificate-SN"] = serial
        else:
            headers["BinancePay-Signature-New"] = signature
            headers["BinancePay-Certificate-SN-New"] = serial
        return headers

    @classmethod
    def load_spanish(cls):
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "payment", "payment_binance_merchant"], ["es_DO"], overwrite=True
        )
        # With a website, its own languages decide the language of its pages.
        if "website" in cls.env:
            spanish = cls.env["res.lang"]._get_data(code="es_DO").id
            cls.env["website"].search([]).language_ids = [Command.link(spanish)]

    @classmethod
    def set_store(cls, new=None, old=None, refreshed_ago=None):
        values = {"binance_cert_new": new or {}, "binance_cert_old": old or {}}
        if refreshed_ago is not None:
            values["binance_cert_refreshed_at"] = fields.Datetime.now() - timedelta(
                seconds=refreshed_ago
            )
        cls.binance.sudo().write(values)
