# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R132: which shop carts must save the payment method. The payment step
itself, with real providers, is tested in
`website_sale_contract_payment_link_demo_test`."""

from odoo.tests import tagged

from .common import ShopContractLinkCommon


@tagged("post_install", "-at_install")
class TestCheckoutRule(ShopContractLinkCommon):
    def test_99_link_cart(self):
        """R132 (acceptance test 99): a cart with a product of CT1 does not have
        to save a payment method."""
        order = self._website_order([(self.plan_enlace, 1)])
        self.assertFalse(self.tokenization_required(order))

    def test_99_link_cart_with_other_products(self):
        """R132: ordinary products in the same cart change nothing, nor do two
        link-paid products of different templates."""
        ct2 = self.ct1.copy({"name": "CT2 anual por enlace"})
        plan_anual = self._contract_product(
            "Plan Enlace anual", ct2, recurring_rule_type="yearly"
        )
        order = self._website_order(
            [(self.plan_enlace, 2), (self.router, 1), (plan_anual, 1)]
        )
        self.assertFalse(self.tokenization_required(order))

    def test_99_mixed_cart(self):
        """R132 (acceptance test 99): with a product of a template that charges
        automatically in the same cart, the payment method must be saved."""
        order = self._website_order([(self.plan_enlace, 1), (self.plan_mensual, 1)])
        self.assertTrue(self.tokenization_required(order))

    def test_r132_saved_method_cart_unchanged(self):
        """R132: a cart that had to save the payment method before this module
        still has to; one that did not still does not."""
        for lines, required in (
            ([(self.plan_mensual, 1)], True),
            ([(self.plan_mensual, 1), (self.router, 1)], True),
            ([(self.plan_mensual, 1), (self.plan_flexible, 1)], True),
            ([(self.plan_flexible, 1)], False),
            ([(self.plan_flexible, 1), (self.plan_enlace, 1)], False),
            ([(self.router, 1)], False),
        ):
            with self.subTest(products=[p.name for p, _qty in lines]):
                order = self._website_order(lines)
                self.assertEqual(self.tokenization_required(order), required)
                self.assertEqual(order._website_contract_requires_token(), required)

    def test_r132_template_switched_to_saved_method(self):
        """R132, R130: when CT1 is switched to charging the saved payment
        method, its products' carts must save the payment method again."""
        order = self._website_order([(self.plan_enlace, 1)])
        self.ct1.write({"charge_by_link": False, "charge_automatically": True})
        self.assertTrue(self.tokenization_required(order))

    def test_r132_order_without_website(self):
        """R132: an order that is not a shop cart is left alone."""
        order = self._website_order([(self.plan_mensual, 1)], website_id=False)
        self.assertFalse(self.tokenization_required(order))
