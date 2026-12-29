# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, tagged

from .common import ShopContractCommon


@tagged("post_install", "-at_install")
class TestCartRules(ShopContractCommon, HttpCase):
    """R40 (acceptance test 34): contract products the shop cannot sell."""

    def setUp(self):
        super().setUp()
        self._use_website()
        self._open_session()

    def add(self, product, quantity=1):
        return self.make_jsonrpc_request(
            "/shop/cart/add",
            {
                "product_template_id": product.product_tmpl_id.id,
                "product_id": product.id,
                "quantity": quantity,
            },
        )

    def assertRefused(self, product):
        result = self.add(product)
        self.assertEqual(result["cart_quantity"], 0)
        self.assertEqual(result["quantity"], 0)
        self.assertTrue(result["notification_info"]["warning"])
        return result["notification_info"]["warning"]

    def test_34_post_paid(self):
        """R40: a copy of Plan Básico mensual set to post-paid is refused, with a
        message."""
        product = self._contract_product(
            "Plan Básico mensual (pospago)",
            self.template_online,
            recurring_invoicing_type="post-paid",
        )
        message = self.assertRefused(product)
        self.assertIn("after each period", message)

    def test_34_start_of_next_period(self):
        """R40: a copy whose start-date method is "start of next period" is
        refused, with a message."""
        product = self._contract_product(
            "Plan Básico mensual (próximo periodo)",
            self.template_online,
            contract_start_date_method="start_next",
        )
        message = self.assertRefused(product)
        self.assertIn("day of purchase", message)

    def test_34_accounts_disabled(self):
        """R40: Plan Básico mensual itself while the website's customer-account
        setting is "disabled"."""
        self.website.account_on_checkout = "disabled"
        message = self.assertRefused(self.plan_mensual)
        self.assertIn("customer account", message)
        # Ordinary products are still sold.
        self.assertEqual(self.add(self.router)["cart_quantity"], 1)

    def test_r40_mixed_cart(self):
        """R40: other contract products mix in one cart with ordinary products
        and with each other."""
        self.assertFalse(self.add(self.plan_mensual)["notification_info"]["warning"])
        self.assertFalse(self.add(self.router)["notification_info"]["warning"])
        result = self.add(self.plan_flexible)
        self.assertFalse(result["notification_info"]["warning"])
        self.assertEqual(result["cart_quantity"], 3)

    def test_r40_model(self):
        """R40: the same rule when the cart is changed through the model."""
        product = self._contract_product(
            "Plan pospago", self.template_online, recurring_invoicing_type="post-paid"
        )
        order = self._website_order([(self.router, 1)])
        result = order._cart_add(product_id=product.id, quantity=1)
        self.assertEqual(result["quantity"], 0)
        self.assertTrue(result["warning"])
        self.assertNotIn(product, order.order_line.product_id)
