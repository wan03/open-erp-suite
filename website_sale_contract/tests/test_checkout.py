# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from .common import ShopContractCommon


@tagged("post_install", "-at_install")
class TestSignIn(ShopContractCommon, HttpCase):
    """R41: a cart with a contract product needs a signed-in customer."""

    def setUp(self):
        super().setUp()
        self._use_website()

    def add_as_public(self, product):
        self._open_session()
        return self.make_jsonrpc_request(
            "/shop/cart/add",
            {
                "product_template_id": product.product_tmpl_id.id,
                "product_id": product.id,
                "quantity": 1,
            },
        )

    def test_r41_public_visitor_sent_to_sign_in(self):
        """R41: the public visitor is sent to the sign-in page, with a way back
        to checkout, although the website's account setting is "optional"."""
        self.assertEqual(self.website.account_on_checkout, "optional")
        self.add_as_public(self.plan_mensual)
        for url in ("/shop/checkout", "/shop/address", "/shop/payment"):
            with self.subTest(url=url):
                self.assertRedirectsTo(
                    self._get(url), "/web/login", redirect="/shop/checkout"
                )

    def test_r41_ordinary_cart_not_sent_to_sign_in(self):
        """R41: a cart without a contract product follows the website's
        setting: the visitor goes on to the address step."""
        self.add_as_public(self.router)
        self.assertRedirectsTo(self._get("/shop/checkout"), "/shop/address")

    def test_r41_signed_in_customer_goes_on(self):
        """R41: once signed in, the customer reaches the checkout steps."""
        order = self._website_order([(self.plan_mensual, 1)])
        self._open_session(order, self.alfa_portal)
        response = self._get("/shop/payment")
        self.assertEqual(response.status_code, 200)
        response = self._get("/shop/checkout")
        if response.status_code in (301, 302, 303):
            self.assertNotIn("/web/login", response.headers["Location"])

    def test_r41_public_cart_cannot_be_paid(self):
        """R41: the server refuses to pay a public cart with a contract
        product, even if the payment step is reached by other means."""
        public = self.website.user_id
        order = self._website_order(
            [(self.plan_mensual, 1)], partner=public.partner_id
        )
        with self.assertRaises(ValidationError):
            order.with_user(public).sudo()._check_cart_is_ready_to_be_paid()
        order.partner_id = self.alfa
        order.with_user(self.alfa_portal).sudo()._check_cart_is_ready_to_be_paid()


@tagged("post_install", "-at_install")
class TestTokenizationRequired(ShopContractCommon):
    """R42: saving the payment method is required when the cart holds a
    contract product whose template charges automatically."""

    def required(self, order):
        return self.env["payment.provider"]._is_tokenization_required(
            sale_order_id=order.id
        )

    def test_r42_required(self):
        """R42: required for Plan Básico mensual, alone or with other lines."""
        self.assertTrue(self.required(self._website_order([(self.plan_mensual, 1)])))
        self.assertTrue(
            self.required(
                self._website_order(
                    [(self.router, 1), (self.plan_flexible, 1), (self.plan_mensual, 1)]
                )
            )
        )

    def test_r42_not_required(self):
        """R42: not required for an ordinary cart, nor for a contract product
        whose template does not charge automatically (test 35, Plan Flexible),
        nor for an order outside the shop."""
        self.assertFalse(self.required(self._website_order([(self.router, 1)])))
        self.assertFalse(self.required(self._website_order([(self.plan_flexible, 1)])))
        backend = self._website_order([(self.plan_mensual, 1)], website_id=False)
        self.assertFalse(self.required(backend))
        self.assertFalse(self.env["payment.provider"]._is_tokenization_required())

    def test_r42_no_express_checkout(self):
        """R42: express checkout is not offered for a cart with a contract
        product (it would also skip the sign-in of R41)."""
        self.assertFalse(
            self._website_order([(self.plan_mensual, 1)])._allow_express_checkout()
        )
        self.assertFalse(
            self._website_order([(self.plan_flexible, 1)])._allow_express_checkout()
        )
        self.assertTrue(self._website_order([(self.router, 1)])._allow_express_checkout())


@tagged("post_install", "-at_install")
class TestContractLinks(ShopContractCommon, HttpCase):
    """R48: the confirmation page and the order's portal page list the
    contracts created from the order."""

    def setUp(self):
        super().setUp()
        self._use_website()
        self.order = self._website_order([(self.plan_mensual, 1), (self.router, 1)])
        self.order.action_confirm()
        self.contract = self.contracts(self.order)
        self.assertEqual(len(self.contract), 1)

    def test_r48_confirmation_page(self):
        self._open_session(user=self.alfa_portal, sale_last_order_id=self.order.id)
        page = self._get("/shop/confirmation").text
        self.assertIn(f'href="/my/contracts/{self.contract.id}"', page)
        self.assertIn(self.contract.name, page)

    def test_r48_order_portal_page(self):
        self._open_session(user=self.alfa_portal)
        page = self._get(f"/my/orders/{self.order.id}").text
        self.assertIn(f'href="/my/contracts/{self.contract.id}"', page)
        self.assertIn(self.contract.name, page)

    def test_r48_no_contract(self):
        """R48: an order without contracts lists none."""
        order = self._website_order([(self.router, 1)])
        order.action_confirm()
        self._open_session(user=self.alfa_portal)
        page = self._get(f"/my/orders/{order.id}").text
        self.assertNotIn("/my/contracts/", page)
