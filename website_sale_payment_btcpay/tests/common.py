# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""A Spanish-speaking web shop of company C1 and a published service, on top
of the sale order S1 and the fake BTCPay of the modules this one extends.
Names, addresses and amounts are fictional."""

import requests

from odoo import Command
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME

from odoo.addons.payment_btcpay_coins.tests.common import sign
from odoo.addons.sale_payment_btcpay.tests.common import SaleBTCPayCommon


class ShopBTCPayCommon(SaleBTCPayCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["portal", "website", "website_sale", "website_sale_payment_btcpay"],
            ["es_DO"],
            overwrite=True,
        )
        spanish = cls.env["res.lang"]._activate_lang("es_DO")
        # The shop of C1 answers on the address the tests' browser uses.
        cls.website = cls.env["website"].create(
            {
                "name": "Tienda Demo",
                "company_id": cls.c1.id,
                "domain": cls.base_url(),
                "language_ids": [Command.set(spanish.ids)],
                "default_lang_id": spanish.id,
            }
        )
        cls.shop_product = cls.env["product.template"].create(
            {
                "name": "Asesoría en línea",
                "type": "service",
                "list_price": 590.0,
                "taxes_id": [Command.clear()],
                "is_published": True,
                "company_id": cls.c1.id,
                "website_id": cls.website.id,
            }
        )
        # The customer's billing address is complete, as the checkout needs.
        cls.p1.write(
            {
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "zip": "10101",
                "phone": "+1 809 555 0101",
            }
        )

    # === the shop, through HTTP as the customer's browser === #

    def shop_cart(self, login="u1"):
        """Put the service in the cart and go to the checkout; returns the
        cart."""
        self.authenticate(login, login * 4)
        self.make_jsonrpc_request(
            self._build_url("/shop/cart/add"),
            {
                "product_template_id": self.shop_product.id,
                "product_id": self.shop_product.product_variant_id.id,
                "quantity": 1,
            },
        )
        response = self.url_open("/shop/checkout")
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        return self.env["sale.order"].search(
            [("website_id", "=", self.website.id), ("partner_id", "=", self.p1.id)],
            order="id desc",
            limit=1,
        )

    def shop_coins(self):
        response = self.url_open("/shop/payment")
        self.assertEqual(response.status_code, 200)
        self.assertIn("/shop/payment", response.url)
        context = self._get_payment_context(response)
        return self.env["payment.method"].browse(context["payment_method_ids"])

    def create_shop_tx(self, order, coin, raw=False):
        call = self._jsonrpc_raw if raw else self.make_jsonrpc_request
        return call(
            self._build_url(f"/shop/payment/transaction/{order.id}"),
            {
                "provider_id": self.b1.id,
                "payment_method_id": coin.id,
                "token_id": None,
                "amount": order.amount_total,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": "/shop/payment/validate",
                "access_token": order._portal_ensure_token(),
            },
        )

    def pay_shop(self, order, coin):
        values = self.create_shop_tx(order, coin)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        return self.tx_of(values)

    def send_webhook(self, event, invoice_id, delivery):
        """BTCPay's webhook, sent without touching the customer's session
        (the helper of `payment_btcpay_coins` logs the test session out), with
        the test cursor cookie like the browser's requests. Touches no
        environment, so that a helper thread can send it."""
        body = self.webhook_body(event, invoice_id, delivery)
        return requests.post(
            f"{self.base_url()}/payment/btcpay/webhook",
            data=body,
            headers={"Content-Type": "application/json", "BTCPay-Sig": sign(body)},
            cookies={TEST_CURSOR_COOKIE_NAME: self.http_request_key},
            timeout=30,
        )

    def webhook_aside(self, event, invoice_id, delivery):
        with self.allow_requests():
            response = self.send_webhook(event, invoice_id, delivery)
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.env.invalidate_all()

    def processing_aside(self, tx, method, paid):
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: paid}
        self.fake.set_invoice(
            invoice_id,
            status="Processing",
            additionalStatus="None",
            paidAmount=self.fake.invoices[invoice_id]["amount"],
        )
        self.webhook_aside("InvoiceProcessing", invoice_id, "D1")
