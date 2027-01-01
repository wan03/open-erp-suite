# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 34 of specs/payment_binance_pay.md (R101, step S4): Binance Pay
is not offered where a saved payment method is needed.

The fixtures are those of `website_sale_contract`'s tests (company "Nube Caribe
SRL", customer "Ferretería Alfa SRL", contract product "Plan Básico mensual"
charged automatically). Binance Pay is added to that company, published, on the
company's bank journal. All data is made up; no test reaches the network.
"""

import re

from odoo.tests import HttpCase, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.payment_binance_merchant.tests.common import API_KEY, SECRET
from odoo.addons.website_sale_contract.tests.common import ShopContractCommon


@tagged("post_install", "-at_install")
class TestNotOffered(ShopContractCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        template = cls.env.ref(
            "payment_binance_merchant.payment_provider_binance_merchant"
        )
        cls.binance = template.sudo().copy({"company_id": cls.company.id})
        cls.binance.write(
            {
                "binance_api_key": API_KEY,
                "binance_secret_key": SECRET,
                "binance_trade_prefix": "OES2",
                "state": "test",
                "is_published": True,
                "journal_id": cls.company_data["default_journal_bank"].id,
            }
        )
        cls.env.ref(
            "payment_binance_merchant.payment_method_binance_merchant"
        ).active = True
        cls.ca.message_subscribe(partner_ids=cls.alfa.ids)

    def setUp(self):
        super().setUp()
        self._use_website()

    def offered(self, url, order=None):
        """The providers whose radio button the page shows to alfa.portal."""
        self._open_session(order, self.alfa_portal)
        response = self.url_open(url, allow_redirects=False)
        self.assertEqual(response.status_code, 200, response.headers.get("Location"))
        return {
            int(value)
            for value in re.findall(r'data-provider-id="(\d+)"', response.text)
        }

    def compatible(self, order):
        """The providers the shop's payment step computes for the cart."""
        return (
            self.env["payment.provider"]
            .with_user(self.alfa_portal)
            .sudo()
            ._get_compatible_providers(
                self.company.id,
                self.alfa.id,
                order.amount_total,
                currency_id=order.currency_id.id,
                sale_order_id=order.id,
            )
        )

    def test_34_shop_cart_without_contract_offers_binance(self):
        """The control case: a cart of an ordinary product offers Binance Pay, so
        the next test fails only because of the contract product."""
        order = self._website_order([(self.router, 1)])
        self.assertIn(self.binance, self.compatible(order))
        self.assertIn(self.binance.id, self.offered("/shop/payment", order))

    def test_34_shop_cart_with_contract(self):
        """R101: a cart holding a contract product charged automatically needs a
        saved payment method; Binance Pay is not offered."""
        order = self._website_order([(self.plan_mensual, 1), (self.router, 1)])
        self.assertNotIn(self.binance, self.compatible(order))
        self.assertNotIn(self.binance.id, self.offered("/shop/payment", order))

    def test_34_my_payment_method(self):
        """R101: `/my/payment_method` only saves payment methods; Binance Pay is not
        there."""
        self.assertNotIn(self.binance.id, self.offered("/my/payment_method"))

    def test_34_express_checkout(self):
        """R101: Binance Pay has no express checkout: the provider does not support
        it, so the setting stays off and the shop's express buttons, which come from
        this search, leave Binance Pay out."""
        self.assertFalse(self.binance.support_express_checkout)
        self.assertFalse(self.binance.allow_express_checkout)
        order = self._website_order([(self.router, 1)])
        express = (
            self.env["payment.provider"]
            .sudo()
            ._get_compatible_providers(
                self.company.id,
                self.alfa.id,
                order.amount_total,
                currency_id=order.currency_id.id,
                is_express_checkout=True,
            )
        )
        self.assertNotIn(self.binance, express)

    def test_34_contract_payment_method_choice(self):
        """R101: `contract_payment_token`'s choice lists only tokens of providers
        that save payment methods. Even a Binance token made by hand for the
        contract's customer is left out, in the back office and on the portal."""
        token = (
            self.env["payment.token"]
            .sudo()
            .create(
                {
                    "provider_id": self.binance.id,
                    "payment_method_id": self.env.ref(
                        "payment_binance_merchant.payment_method_binance_merchant"
                    ).id,
                    "partner_id": self.alfa.id,
                    "payment_details": "ficticio",
                    "provider_ref": "binance-ficticio-01",
                }
            )
        )
        self.assertEqual(token.company_id, self.ca.company_id)
        self.assertNotIn(token, self.ca._charge_usable_tokens())
        self.assertIn(self.binance.name, self.ca._charge_token_problem(token))
        # The back-office field offers the same tokens.
        field = self.env["contract.contract"]._fields["payment_token_id"]
        domain = safe_eval(
            field.domain,
            {
                "commercial_partner_id": self.ca.commercial_partner_id.id,
                "company_id": self.ca.company_id.id,
            },
        )
        choice = self.env["payment.token"].search(domain)
        self.assertNotIn(token, choice)
        # The portal page of the contract.
        self._open_session(user=self.alfa_portal)
        page = self.url_open(f"/my/contracts/{self.ca.id}").text
        self.assertIn('id="contract_payment_method"', page)
        self.assertNotIn(f'value="{token.id}"', page)
        self.assertNotIn("binance-ficticio-01", page)
