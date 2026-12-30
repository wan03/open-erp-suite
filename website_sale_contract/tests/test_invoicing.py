# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged

from .common import ShopContractCommon


@tagged("post_install", "-at_install")
class TestOrderInvoice(ShopContractCommon):
    def test_r46_forced_invoicing_leaves_contract_lines(self):
        """R46 (§0.2 point 4): Community's automatic invoice forces the lines of a
        paid order to be invoiced. The order's invoice still holds only the
        ordinary lines; the contract product is invoiced by its contract."""
        order = self._website_order([(self.plan_mensual, 1), (self.router, 1)])
        order.action_confirm()
        order._force_lines_to_invoice_policy_order()
        plan_line = order.order_line.filtered(
            lambda line: line.product_id == self.plan_mensual
        )
        self.assertEqual(plan_line.qty_to_invoice, 0.0)
        invoice = order._create_invoices(final=True)
        self.assertEqual(invoice.invoice_line_ids.product_id, self.router)
        self.assertAlmostEqual(invoice.amount_total, 2360.0)

    def test_r46_contract_lines_only(self):
        """R46: an order with contract products only makes no invoice of its
        own."""
        order = self._website_order([(self.plan_mensual, 1)])
        order.action_confirm()
        order._force_lines_to_invoice_policy_order()
        invoices = order.with_context(
            raise_if_nothing_to_invoice=False
        )._create_invoices(final=True)
        self.assertFalse(invoices)

    def test_36_backend_order_follows_company_option(self):
        """R43, acceptance test 36 (second part): with the company option
        `create_contract_at_sale_order_confirmation` off, a back-end quotation
        confirmed by a salesperson creates no contract. So does a website order
        confirmed in the back end without a payment transaction."""
        self.company.create_contract_at_sale_order_confirmation = False
        quotation = self._website_order([(self.plan_mensual, 1)], website_id=False)
        quotation.with_user(self.vendedor).action_confirm()
        self.assertEqual(quotation.state, "sale")
        self.assertFalse(self.contracts(quotation))
        website_order = self._website_order([(self.plan_mensual, 1)])
        website_order.action_confirm()
        self.assertFalse(self.contracts(website_order))
