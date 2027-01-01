# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/payment_binance_pay.md, acceptance tests 33 and 34 (step S4).

Everything is fictional. The company is the spec's "Panadería Ficticia del Caribe"
(country DO, currency DOP) with the Dominican chart of accounts, and its own website.
Binance is the fake of `payment_binance_merchant`'s tests: it prices each order at
61.50 DOP per USDT and sends the customer to a local page that stands in for Binance's
checkout. The test then posts a signed PAY_SUCCESS webhook, as Binance would.
"""

import base64
import itertools
from decimal import Decimal
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from odoo import Command, fields
from odoo.tests import HttpCase, new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.payment_binance_merchant import utils
from odoo.addons.payment_binance_merchant.tests.common import (
    API_KEY,
    HTTP_PATCH,
    SECRET,
    SERIAL,
    W1,
    FakeBinance,
    ok,
)

CREATE = "/binancepay/openapi/v3/order"
CLOSE = "/binancepay/openapi/order/close"
WEBHOOK = "/payment/binance_merchant/webhook"
# The local page that stands in for Binance's checkout (spec, test 33).
FAKE_CHECKOUT = "/payment/status?fake_binance_checkout=1"
RATE = Decimal("61.50")  # DOP per USDT, as in the spec's fixtures
PORTAL_LOGIN = "ana_ficticia"


class PlacesCommon(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def get_default_groups(cls):
        # The test user also sets up the shop, events and the point of sale.
        no_group = cls.env["res.groups"].browse()
        return (
            super().get_default_groups()
            | cls.quick_ref("sales_team.group_sale_manager")
            | cls.quick_ref("website.group_website_designer")
            | cls.quick_ref("event.group_event_manager")
            | cls.quick_ref("point_of_sale.group_pos_manager")
            # A sales user who confirms an order needs it when mrp is installed.
            | (cls.env.ref("mrp.group_mrp_user", False) or no_group)
        )

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.name = "Panadería Ficticia del Caribe"
        cls.dop = cls.env.ref("base.DOP")
        cls.dop.active = True
        assert cls.company.currency_id == cls.dop, cls.company.currency_id.name
        cls.country_do = cls.env.ref("base.do")
        cls.bank_journal = cls.company_data["default_journal_bank"]

        cls.website = cls.env["website"].create(
            {
                "name": "Panadería Ficticia",
                "company_id": cls.company.id,
                "domain": cls.base_url(),
            }
        )
        cls.tax_itbis = cls.env["account.tax"].create(
            {
                "name": "ITBIS 18% (prueba)",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "price_include_override": "tax_excluded",
                "company_id": cls.company.id,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Pan de agua (docena)",
                "type": "consu",
                "list_price": 1000.0,
                "taxes_id": [Command.set(cls.tax_itbis.ids)],
                "website_published": True,
                "sale_ok": True,
                "invoice_policy": "order",
                "property_account_income_id": cls.company_data[
                    "default_account_revenue"
                ].id,
            }
        )
        cls.portal_user = new_test_user(
            cls.env,
            login=PORTAL_LOGIN,
            password=PORTAL_LOGIN,
            name="Ana Ficticia Pérez",
            email="ana@example.do",
            groups="base.group_portal",
            company_id=cls.company.id,
        )
        cls.customer = cls.portal_user.partner_id
        cls.customer.write(
            {
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "zip": "10101",
                "phone": "+1 809 555 0101",
                "country_id": cls.country_do.id,
            }
        )

        # Binance Pay in the company, the only provider there.
        cls.env["payment.provider"].search(
            [("company_id", "=", cls.company.id)]
        ).state = "disabled"
        template = cls.env.ref(
            "payment_binance_merchant.payment_provider_binance_merchant"
        )
        cls.binance = template.sudo().copy({"company_id": cls.company.id}).sudo(False)
        cls.webhook_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = (
            cls.webhook_key.public_key()
            .public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode()
        )
        cls.binance.sudo().write(
            {
                "binance_api_key": API_KEY,
                "binance_secret_key": SECRET,
                "binance_trade_prefix": "OES1",
                "state": "test",
                "is_published": True,
                "journal_id": cls.bank_journal.id,
                "binance_cert_new": {SERIAL: pem},
                "binance_cert_refreshed_at": fields.Datetime.now(),
            }
        )
        cls.pm_binance = cls.env.ref(
            "payment_binance_merchant.payment_method_binance_merchant"
        )
        cls.pm_binance.active = True

    def setUp(self):
        super().setUp()
        self.fake = FakeBinance()
        self.prepay_ids = itertools.count(390000000000000101)
        self.fake.set(CREATE, self._create_answer)
        self.fake.set(CLOSE, ok(True))
        self.startPatcher(patch(HTTP_PATCH, new=self.fake))

    # Fake Binance ----------------------------------------------------------

    def _create_answer(self, body):
        """Create Order: the fiat amount at 61.50 DOP per USDT, and a checkout
        page on this server."""
        fiat = Decimal(str(body["fiatAmount"]))
        return ok(
            {
                "prepayId": str(next(self.prepay_ids)),
                "terminalType": "WEB",
                "expireTime": int(fields.Datetime.now().timestamp() * 1000) + 3600000,
                "qrcodeLink": "https://public.bnbstatic.com/static/payment/ficticio.jpg",
                "qrContent": "https://app.binance.com/qr/dplkficticio01",
                "checkoutUrl": self.base_url() + FAKE_CHECKOUT,
                "deeplink": "bnc://app.binance.com/payment/secpay?tempToken=FICTICIO",
                "universalUrl": "https://app.binance.com/payment/secpay?linkToken=F",
                "currency": "USDT",
                "totalFee": str(utils.round8(fiat / RATE)),
                "fiatCurrency": body["fiatCurrency"],
                "fiatAmount": str(fiat),
            }
        )

    # Payments ------------------------------------------------------------

    def binance_txs(self):
        return self.env["payment.transaction"].search(
            [("provider_id", "=", self.binance.id), ("operation", "!=", "refund")]
        )

    def webhook_body(self, tx):
        """A W1-shaped PAY_SUCCESS for ``tx``: its trade number, prepay id and
        order amount."""
        amount = str(utils.round8(utils.to_decimal(tx.binance_order_amount)))
        return (
            W1[2]
            .replace("OES1S00042Z17", tx.binance_trade_no)
            .replace("390000000000000017", tx.provider_reference)
            .replace("19.18699187", amount)
        )

    def post_webhook(self, tx):
        """Binance confirms the payment; then the post-processing runs, as the
        status page or the scheduled action would."""
        body = self.webhook_body(tx)
        timestamp, nonce = "1798700300000", "MnBvCxZlKjHgFdSaPoIuYtReWqMnBvCx"
        signature = self.webhook_key.sign(
            f"{timestamp}\n{nonce}\n{body}\n".encode(),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        response = self.url_open(
            WEBHOOK,
            data=body.encode(),
            headers={
                "Content-Type": "application/json",
                "BinancePay-Timestamp": timestamp,
                "BinancePay-Nonce": nonce,
                "BinancePay-Signature-New": base64.b64encode(signature).decode(),
                "BinancePay-Certificate-SN-New": SERIAL,
            },
        )
        self.assertEqual(
            response.json(), {"returnCode": "SUCCESS", "returnMessage": None}
        )
        tx.invalidate_recordset()
        self.assertEqual(tx.state, "done", tx.state_message)
        if not tx.is_post_processed:
            tx.sudo()._post_process()
        return tx

    def pay_in_browser(self, url, tour, login=None, **kwargs):
        """Run ``tour`` from ``url``; it picks Binance Pay and lands on the fake
        checkout. Return the one transaction it made, still pending."""
        before = self.binance_txs()
        self.start_tour(url, tour, login=login, **kwargs)
        txs = self.binance_txs() - before
        self.assertEqual(len(txs), 1, "The tour made no Binance transaction")
        self.assertEqual(txs.state, "pending", txs.state_message)
        self.assertEqual(len(self.fake.calls_to(CREATE)), 1)
        return txs

    # Documents -----------------------------------------------------------

    def make_quotation(self, **values):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "require_signature": False,
                "require_payment": True,
                "prepayment_percent": 1.0,
                "order_line": [
                    Command.create(
                        {"product_id": self.product.id, "product_uom_qty": 1}
                    )
                ],
                **values,
            }
        )
        order.action_quotation_sent()
        self.assertEqual(order.amount_total, 1180.0)
        return order

    def make_invoice(self, **values):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "quantity": 1,
                            "price_unit": 1000.0,
                            "tax_ids": [Command.set(self.tax_itbis.ids)],
                        }
                    )
                ],
                **values,
            }
        )
        invoice.action_post()
        self.assertEqual(invoice.amount_total, 1180.0)
        return invoice

    def assert_invoice_paid(self, invoice, tx):
        """Test 33: one posted payment of 1,180.00 DOP on the provider's journal."""
        payment = tx.payment_id
        self.assertEqual(len(payment), 1)
        self.assertIn(payment.state, ("in_process", "paid"))
        self.assertEqual(payment.amount, 1180.0)
        self.assertEqual(payment.currency_id, self.dop)
        self.assertEqual(payment.journal_id, self.bank_journal)
        self.assertTrue(payment.move_id)
        self.assertEqual(payment.move_id.state, "posted")
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEqual(
            self.env["account.payment"].search_count(
                [("payment_transaction_id", "=", tx.id)]
            ),
            1,
        )
