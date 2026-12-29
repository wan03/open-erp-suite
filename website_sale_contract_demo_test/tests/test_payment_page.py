# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import re

from odoo.tests import HttpCase, tagged

from .common import ShopContractDemoCommon

TOKEN_NOTICE = "will be saved and used to pay the later invoices of your contract"
NO_PROVIDER = "No payment method available"


@tagged("post_install", "-at_install")
class TestPaymentStep(ShopContractDemoCommon, HttpCase):
    """R42: the payment step of a cart with a contract product."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider.allow_express_checkout = True
        cls.manual_provider = cls._demo_provider_copy(
            "Demo con captura manual", capture_manually=True
        )

    @classmethod
    def _demo_provider_copy(cls, name, **values):
        provider = (
            cls.env.ref("payment.payment_provider_demo")
            .sudo()
            .copy({"company_id": cls.company.id})
        )
        provider.write(
            {
                "name": name,
                "state": "test",
                "is_published": True,
                "allow_tokenization": True,
                "journal_id": cls.bank_journal.id,
                "payment_method_ids": [(6, 0, cls.demo_method.ids)],
                **values,
            }
        )
        return provider

    def setUp(self):
        super().setUp()
        self._use_website()

    def page(self, lines, url="/shop/payment"):
        order = self._website_order(lines)
        self._open_session(order, self.alfa_portal)
        response = self.url_open(url, allow_redirects=False)
        self.assertEqual(response.status_code, 200, response.headers.get("Location"))
        return response.text

    def offered(self, page):
        return {
            int(value)
            for value in re.findall(r'data-provider-id="(\d+)"', page)
        }

    def compatible(self, order):
        """The providers the payment step offers to alfa.portal for the order
        (`sale` portal `_get_payment_values`)."""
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

    def test_31_payment_step(self):
        """R42 (acceptance test 31, payment step): Demo is offered, the provider
        that captures manually is not, no "save" checkbox is shown, the sentence
        about saving the payment method is."""
        page = self.page([(self.plan_mensual, 1)])
        self.assertIn(self.provider.id, self.offered(page))
        self.assertNotIn('name="o_payment_tokenize_checkbox"', page)
        self.assertIn(TOKEN_NOTICE, page)
        compatible = self.compatible(self._website_order([(self.plan_mensual, 1)]))
        self.assertIn(self.provider, compatible)
        self.assertNotIn(self.manual_provider, compatible)

    def test_r42_ordinary_cart(self):
        """R42: an ordinary cart is left as Community shows it: both providers,
        the "save" choice, no sentence."""
        page = self.page([(self.router, 1)])
        self.assertIn(self.provider.id, self.offered(page))
        self.assertIn('name="o_payment_tokenize_checkbox"', page)
        self.assertNotIn(TOKEN_NOTICE, page)
        compatible = self.compatible(self._website_order([(self.router, 1)]))
        self.assertIn(self.provider, compatible)
        self.assertIn(self.manual_provider, compatible)

    def test_r42_no_express_checkout(self):
        """R42: no express checkout buttons for a cart with a contract product."""
        self.assertIn(
            "o_express_checkout_container", self.page([(self.router, 1)], "/shop/cart")
        )
        self.assertNotIn(
            "o_express_checkout_container",
            self.page([(self.plan_mensual, 1)], "/shop/cart"),
        )

    def test_35_wire_transfer_only(self):
        """R42 (acceptance test 35): with only Wire Transfer published, the cart
        with Plan Básico mensual offers no payment method (Community's message);
        the cart with Plan Flexible offers Wire Transfer."""
        (self.provider | self.manual_provider).is_published = False
        transfer = self._wire_transfer_provider()
        page = self.page([(self.plan_mensual, 1)])
        self.assertNotIn(transfer.id, self.offered(page))
        self.assertIn(NO_PROVIDER, page)
        page = self.page([(self.plan_flexible, 1)])
        self.assertIn(transfer.id, self.offered(page))
        self.assertNotIn(TOKEN_NOTICE, page)

    def test_r42_saved_tokens(self):
        """R42: the customer's usable saved payment methods may be used; those
        of a provider that captures manually are not offered."""
        usable = self._token(self.alfa, "5555", "done")
        manual = self._token(self.alfa, "6666", "done", provider=self.manual_provider)
        page = self.page([(self.plan_mensual, 1)])
        tokens = {
            int(value)
            for value in re.findall(
                r'data-payment-option-type="token"[^>]*?data-payment-option-id="(\d+)"',
                page,
            )
        }
        self.assertIn(usable.id, tokens)
        self.assertNotIn(manual.id, tokens)
