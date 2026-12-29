# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import ShopContractDemoCommon


@tagged("post_install", "-at_install")
class TestShopTour(ShopContractDemoCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self._use_website()
        # Express checkout is allowed by the provider, so that the tour can show
        # that the cart does not offer it (R42).
        self.provider.allow_express_checkout = True
        # Test 31: the customer pays with a new card, so the shared data's saved
        # card T-ok is put away (a saved card folds the other payment methods
        # away on the payment step).
        self.t_ok.action_archive()

    def test_31_37_tour(self):
        """R39, R41-R45, R48 (acceptance tests 31 and 37, tour). The browser
        runs at today's date, so the cart is made two days old between the two
        parts of the tour instead of freezing time (test 31's dates are checked
        without the browser in test_purchase)."""
        self.start_tour(
            self.plan_mensual.product_tmpl_id.website_url,
            "website_sale_contract_cart_tour",
            login=None,
        )
        order = self.env["sale.order"].search(
            [
                ("website_id", "=", self.website.id),
                ("partner_id", "=", self.alfa.id),
                ("state", "=", "draft"),
            ]
        )
        self.assertEqual(len(order), 1)
        today = fields.Date.context_today(
            self.env["sale.order"].with_user(self.alfa_portal)
        )
        cart_day = today - timedelta(days=2)
        order.order_line.date_start = cart_day
        self.assertEqual(order.order_line.date_start, cart_day)

        self.start_tour(
            "/shop/checkout", "website_sale_contract_pay_tour", login="alfa.portal"
        )

        self.assertEqual(order.state, "sale")
        tx = order.transaction_ids
        self.assertEqual(tx.state, "done")
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertEqual(contract.partner_id, self.alfa)
        line = contract.contract_line_ids
        self.assertEqual(line.product_id, self.plan_mensual)
        self.assertEqual(line.quantity, 1)
        self.assertEqual(line.price_unit, 1500.0)
        # Test 37: the payment day, not the day of the cart.
        end = today + relativedelta(months=1) - timedelta(days=1)
        self.assertEqual(line.date_start, today)
        self.assertEqual(line.date_end, end)
        self.assertTrue(line.is_auto_renew)
        self.assertEqual(line.last_date_invoiced, end)
        self.assertTrue(contract.charge_automatically)
        self.assertTrue(tx.token_id)
        self.assertNotEqual(tx.token_id, self.t_ok)
        self.assertEqual(contract.payment_token_id, tx.token_id)
        self.assertEqual(contract.payment_token_id.payment_details, "4242")
        invoice = self.contract_invoice(contract)
        self.assertEqual(invoice.invoice_date, today)
        self.assertAlmostEqual(invoice.amount_total, 1770.0)
        self.assertEqual(invoice.state, "posted")
        self.assertIn(invoice, tx.invoice_ids)
        self.assertAlmostEqual(invoice.amount_residual, 0.0)
        self.assertFalse(order.invoice_ids - invoice)
