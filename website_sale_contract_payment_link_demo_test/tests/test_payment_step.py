# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import re

from odoo.tests import HttpCase, tagged

from .common import (
    NO_PROVIDER,
    TOKEN_NOTICE,
    TOKENIZE_CHECKBOX,
    ShopContractLinkDemoCommon,
)


@tagged("post_install", "-at_install")
class TestPaymentStep(ShopContractLinkDemoCommon, HttpCase):
    """R132: the payment step of a cart with a link-paid contract product."""

    def setUp(self):
        super().setUp()
        self._use_website()
        self.transfer = self._wire_transfer_provider()

    def page(self, lines):
        order = self._website_order(lines)
        self._open_session(order, self.alfa_portal)
        response = self.url_open("/shop/payment", allow_redirects=False)
        self.assertEqual(response.status_code, 200, response.headers.get("Location"))
        return response.text

    def offered(self, page):
        return {int(value) for value in re.findall(r'data-provider-id="(\d+)"', page)}

    def test_99_wire_transfer_offered(self):
        """R132 (acceptance test 99): with only Wire Transfer published, the cart
        with CT1's product offers Wire Transfer and says nothing about saving a
        payment method. With a product of an auto-charged template in the same
        cart, Wire Transfer is not offered (Community's message)."""
        self.provider.is_published = False
        page = self.page([(self.plan_enlace, 1)])
        self.assertEqual(self.offered(page), {self.transfer.id})
        self.assertNotIn(TOKEN_NOTICE, page)
        self.assertNotIn(NO_PROVIDER, page)
        page = self.page([(self.plan_enlace, 1), (self.plan_mensual, 1)])
        self.assertNotIn(self.transfer.id, self.offered(page))
        self.assertIn(NO_PROVIDER, page)

    def test_r132_saving_is_a_choice(self):
        """R132: a provider that can save payment methods is offered for the
        link-paid cart with Community's "save" choice, which the customer may
        leave unticked."""
        page = self.page([(self.plan_enlace, 1)])
        self.assertEqual(self.offered(page), {self.provider.id, self.transfer.id})
        self.assertIn(TOKENIZE_CHECKBOX, page)
        self.assertNotIn(TOKEN_NOTICE, page)

    def test_r132_saved_method_cart_unchanged(self):
        """R132: a cart with an auto-charged product is shown as before this
        module: only the provider that can save payment methods, the sentence
        about saving it, and no "save" choice."""
        for lines in (
            [(self.plan_mensual, 1)],
            [(self.plan_mensual, 1), (self.plan_enlace, 1)],
        ):
            with self.subTest(products=[p.name for p, _qty in lines]):
                page = self.page(lines)
                self.assertEqual(self.offered(page), {self.provider.id})
                self.assertIn(TOKEN_NOTICE, page)
                self.assertNotIn(TOKENIZE_CHECKBOX, page)
