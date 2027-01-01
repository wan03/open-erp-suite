# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Invoices of order charges (R57.2) read as the same invoices made by hand:
Community writes an order's down-payment and final invoices in the
customer's language, and a charge does the same, falling back on the
company's language rather than the salesperson's. The charge's own messages
stay in the salesperson's language.

Rosa works in English, Hotel Brisa reads Spanish, and the payments are
processed as a provider's notification does it, with no language."""

from odoo.tests import tagged

from .common import SaleChargeCommon


@tagged("post_install", "-at_install")
class TestOrderInvoiceLanguage(SaleChargeCommon):
    def setUp(self):
        super().setUp()
        self.rosa.lang = "en_US"
        self.set_policy("auto_post")

    def pay_down_payment(self, order):
        charge = self.order_charge(order)
        self.assertEqual(charge.amount, 11800.0)
        with self.invoice_languages() as languages:
            self.pay_unattended(charge)
        self.assertEqual(order.state, "sale")
        return charge, languages

    def test_39_down_payment_in_the_customers_language(self):
        """R57.2 (test 39, customer's language): the down-payment invoice of
        S00010 is made and posted in Hotel Brisa's Spanish ("Anticipo");
        the charge's message is in Rosa's English."""
        order = self.create_order()
        charge, languages = self.pay_down_payment(order)
        deposit = charge.sudo().charge_invoice_ids
        self.assertEqual(deposit.state, "posted")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": ["es_DO"]})
        self.assertEqual(deposit.invoice_line_ids.mapped("name"), ["Anticipo"])
        self.assertIn(
            "Charge paid: RD$ 11,800.00 with Método P-Tarjeta.", self.bodies(charge)
        )

    def test_39_final_invoice_in_the_customers_language(self):
        """R57.2 (test 39, customer's language): the rest of S00010, paid by
        a second charge, gives the final invoice in Hotel Brisa's Spanish:
        the product's Spanish name and the "Anticipos" section that deducts
        the down payment."""
        self.mesa.with_context(lang="en_US").name = "Dining table"
        order = self.create_order()
        self.pay_down_payment(order)
        rest = self.order_charge(order)
        self.assertEqual(rest.amount, 11800.0)
        with self.invoice_languages() as languages:
            self.pay_unattended(rest)
        final = rest.sudo().charge_invoice_ids
        self.assertEqual(final.state, "posted")
        self.assertEqual(final.amount_total, 11800.0)
        self.assertEqual(languages, {"created": ["es_DO"], "posted": ["es_DO"]})
        product_line = final.invoice_line_ids.filtered("product_id")
        self.assertEqual(product_line.name, "Mesa de comedor")
        section = final.invoice_line_ids.filtered(
            lambda line: line.display_type == "line_section"
        )
        self.assertEqual(section.mapped("name"), ["Anticipos"])
        self.assertTrue(self.deduction_lines(final).name.startswith("Anticipo"))
        self.assertIn(
            "Charge paid: RD$ 11,800.00 with Método P-Tarjeta.", self.bodies(rest)
        )

    def test_39_customer_without_language(self):
        """R57.2 (test 39, customer's language): for a customer with no
        language, the down-payment invoice is in the company's Spanish, not
        in Rosa's English."""
        self.company.partner_id.lang = "es_DO"
        self.brisa.lang = False
        order = self.create_order()
        charge, languages = self.pay_down_payment(order)
        deposit = charge.sudo().charge_invoice_ids
        self.assertEqual(deposit.state, "posted")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": ["es_DO"]})
        self.assertEqual(deposit.invoice_line_ids.mapped("name"), ["Anticipo"])
