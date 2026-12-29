# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import ShopContractDemoCommon

DIFFERENCE_TEXT = "differs from the invoices linked to it"


@tagged("post_install", "-at_install")
class TestPurchase(ShopContractDemoCommon):
    def test_31_contract_bought_and_paid(self):
        """R43, R44, R45, R48 (acceptance test 31 without the browser, and test
        37): a cart made on 2026-05-08 and paid on 2026-05-10 with the demo card
        4242."""
        with self.at("2026-05-08 12:00:00"):
            order = self._website_order([(self.plan_mensual, 1)])
        with self.at("2026-05-10 12:00:00"):
            tx = self.pay(order)
        self.assertEqual(tx.state, "done")
        self.assertEqual(order.state, "sale")
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertEqual(contract.partner_id, self.alfa)
        line = contract.contract_line_ids
        self.assertEqual(line.product_id, self.plan_mensual)
        self.assertEqual(line.quantity, 1)
        self.assertEqual(line.price_unit, 1500.0)
        # R43 step 1 (test 37): the payment day, not the day of the cart.
        self.assertEqual(line.date_start, date(2026, 5, 10))
        self.assertEqual(line.date_end, date(2026, 6, 9))
        self.assertTrue(line.is_auto_renew)
        self.assertEqual(line.last_date_invoiced, date(2026, 6, 9))
        # R44
        self.assertTrue(contract.charge_automatically)
        self.assertTrue(tx.token_id)
        self.assertEqual(contract.payment_token_id, tx.token_id)
        self.assertEqual(contract.payment_token_id.payment_details, "4242")
        # R45
        invoice = self.contract_invoice(contract)
        self.assertEqual(invoice.invoice_date, date(2026, 5, 10))
        self.assertAlmostEqual(invoice.amount_total, 1770.0)
        self.assertEqual(invoice.state, "posted")
        self.assertIn(invoice, tx.invoice_ids)
        self.assertAlmostEqual(invoice.amount_residual, 0.0)
        # R46: the order has no other invoice.
        self.assertFalse(order.invoice_ids - invoice)
        self.assertEqual(tx.invoice_ids, invoice)

        # Continued without the browser: OCA's renewal, invoicing and the
        # automatic charge of contract_payment_token.
        with self.at("2026-05-11 06:00:00"):
            self.env["contract.line"].cron_renew_contract_line()
        self.assertEqual(line.date_end, date(2026, 7, 9))
        self.invoice_job("2026-06-10 06:00:00")
        second = contract._get_related_invoices() - invoice
        self.assertEqual(len(second), 1)
        self.assertEqual(second.invoice_date, date(2026, 6, 10))
        self.assertAlmostEqual(second.amount_total, 1770.0)
        self.charge_job("2026-06-10 08:00:00")
        attempt = self.attempts(contract)
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(attempt.invoice_id, second)
        self.assertEqual(attempt.transaction_id.token_id, tx.token_id)
        self.assertAlmostEqual(second.amount_residual, 0.0)

    def test_32_contract_and_goods_automatic_invoice(self):
        """R46, R45 (acceptance test 32): Plan Básico mensual and Router WiFi,
        4,130.00, with the automatic invoice on."""
        order = self._website_order([(self.plan_mensual, 1), (self.router, 1)])
        self.assertAlmostEqual(order.amount_total, 4130.0)
        tx = self.pay(order)
        contract = self.contracts(order)
        contract_invoice = self.contract_invoice(contract)
        order_invoice = order.invoice_ids - contract_invoice
        self.assertEqual(len(order_invoice), 1)
        self.assertAlmostEqual(order_invoice.amount_total, 2360.0)
        self.assertEqual(order_invoice.invoice_line_ids.product_id, self.router)
        self.assertAlmostEqual(contract_invoice.amount_total, 1770.0)
        self.assertEqual(tx.invoice_ids, order_invoice | contract_invoice)
        self.assertAlmostEqual(tx.payment_id.amount, 4130.0)
        self.assertEqual(
            tx.payment_id.reconciled_invoice_ids, order_invoice | contract_invoice
        )
        self.assertAlmostEqual(order_invoice.amount_residual, 0.0)
        self.assertAlmostEqual(contract_invoice.amount_residual, 0.0)
        plan_lines = self.env["account.move.line"].search(
            [
                ("product_id", "=", self.plan_mensual.id),
                ("display_type", "=", "product"),
            ]
        )
        self.assertEqual(plan_lines.move_id, contract_invoice)
        # R47: the amounts agree, so no message.
        self.assertNotIn(DIFFERENCE_TEXT, self.order_messages(order))

    def test_33_automatic_invoice_off(self):
        """R45, R46, R47 (acceptance test 33): as test 32, automatic invoice
        off."""
        self.env["ir.config_parameter"].sudo().set_param(
            "sale.automatic_invoice", False
        )
        order = self._website_order([(self.plan_mensual, 1), (self.router, 1)])
        tx = self.pay(order)
        contract = self.contracts(order)
        contract_invoice = self.contract_invoice(contract)
        self.assertEqual(contract_invoice.state, "posted")
        self.assertAlmostEqual(contract_invoice.amount_total, 1770.0)
        self.assertAlmostEqual(contract_invoice.amount_residual, 0.0)
        self.assertFalse(order.invoice_ids - contract_invoice)
        self.assertEqual(tx.invoice_ids, contract_invoice)
        # The rest of the payment is the customer's outstanding credit.
        receivable = tx.payment_id.move_id.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        self.assertAlmostEqual(sum(receivable.mapped("amount_residual")), -2360.0)
        messages = self.order_messages(order)
        self.assertIn(DIFFERENCE_TEXT, messages)
        self.assertIn("2,360.00", messages)

    def test_35_wire_transfer(self):
        """R42, R44 (acceptance test 35): with only Wire Transfer published, a
        contract product whose template does not charge automatically is paid by
        transfer; the contract has no payment method and its first invoice is
        reconciled when the transfer is confirmed."""
        self.provider.is_published = False
        transfer = self._wire_transfer_provider()
        order = self._website_order([(self.plan_flexible, 1)])
        tx = self.pay(order, provider=transfer)
        self.assertEqual(tx.state, "pending")
        self.assertFalse(self.contracts(order))
        # The transfer is confirmed later, in another request. Community's
        # `sale.order.amount_paid` depends on the transactions but not on their
        # state, so the cache of the pending step is dropped first.
        self.env.invalidate_all()
        tx._set_done()
        tx._post_process()
        self.assertEqual(order.state, "sale")
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertFalse(contract.charge_automatically)
        self.assertFalse(contract.payment_token_id)
        invoice = self.contract_invoice(contract)
        self.assertEqual(invoice.state, "posted")
        self.assertAlmostEqual(invoice.amount_residual, 0.0)

    def test_36_company_option_off(self):
        """R43 (acceptance test 36): with the company option off, a paid
        website order still creates its contract and first invoice."""
        self.company.create_contract_at_sale_order_confirmation = False
        order = self._website_order([(self.plan_mensual, 1)])
        self.pay(order)
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        invoice = self.contract_invoice(contract)
        self.assertAlmostEqual(invoice.amount_residual, 0.0)

    def test_r44_token_of_another_customer(self):
        """R44: when the confirming transaction's payment method cannot be used
        for the contract (here it belongs to the invoicing contact of another
        company), the contract keeps no payment method and says why."""
        order = self._website_order([(self.plan_mensual, 1)])
        order.partner_invoice_id = self.beta
        tx = self.pay(order)
        self.assertEqual(tx.token_id.partner_id, self.beta)
        contract = self.contracts(order)
        self.assertTrue(contract.charge_automatically)
        self.assertFalse(contract.payment_token_id)
        self.assertIn("another customer", self.messages(contract))

    def test_r44_no_token_saved(self):
        """R44: when no payment method was saved at checkout, the contract keeps
        none and says so."""
        order = self._website_order([(self.plan_mensual, 1)])
        self.patch(
            self.registry["payment.provider"],
            "_is_tokenization_required",
            lambda provider, **kwargs: False,
        )
        tx = self.pay(order)
        self.assertFalse(tx.token_id)
        contract = self.contracts(order)
        self.assertFalse(contract.payment_token_id)
        self.assertIn("No payment method was saved", self.messages(contract))

    def test_r44_paid_with_saved_token(self):
        """R42, R44: paying with one of the customer's saved payment methods; it
        becomes the contract's payment method."""
        token = self._token(self.pedro, "5555", "done")
        order = self._website_order([(self.plan_mensual, 1)])
        tx = self.pay(order, token=token)
        self.assertEqual(tx.state, "done")
        contract = self.contracts(order)
        self.assertEqual(contract.payment_token_id, token)
        self.assertAlmostEqual(self.contract_invoice(contract).amount_residual, 0.0)

    def test_r45_first_invoice_fails(self):
        """R45: if posting the first invoice fails, the order is still confirmed
        and the contract kept; a message on the order and an activity for the
        salesperson name the error; the payment stays unreconciled."""
        original = self.registry["account.move"].action_post

        def action_post(moves):
            if moves.invoice_line_ids.contract_line_id:
                raise UserError(moves.env._("Prueba de contabilización"))
            return original(moves)

        self.patch(self.registry["account.move"], "action_post", action_post)
        order = self._website_order([(self.plan_mensual, 1)])
        tx = self.pay(order)
        self.assertEqual(order.state, "sale")
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertFalse(contract._get_related_invoices())
        self.assertIn("Prueba de contabilización", self.order_messages(order))
        activity = order.activity_ids.filtered(lambda a: a.user_id == self.vendedor)
        self.assertEqual(len(activity), 1)
        self.assertIn("Prueba de contabilización", str(activity.note))
        self.assertFalse(tx.invoice_ids)
        self.assertAlmostEqual(tx.payment_id.amount, 1770.0)
        self.assertFalse(tx.payment_id.reconciled_invoice_ids)

    def test_r43_two_templates(self):
        """R43-R46: contract products of two templates make two contracts, each
        with its first invoice; the payment is reconciled with both, and only
        the contract whose template charges automatically keeps the payment
        method."""
        order = self._website_order([(self.plan_mensual, 1), (self.plan_flexible, 2)])
        self.assertAlmostEqual(order.amount_total, 5310.0)
        tx = self.pay(order)
        contracts = self.contracts(order)
        self.assertEqual(len(contracts), 2)
        charged = contracts.filtered("charge_automatically")
        self.assertEqual(charged.contract_template_id, self.template_online)
        self.assertEqual(charged.payment_token_id, tx.token_id)
        other = contracts - charged
        self.assertEqual(other.contract_template_id, self.template_no_charge)
        self.assertFalse(other.payment_token_id)
        invoices = charged._get_related_invoices() | other._get_related_invoices()
        self.assertEqual(sorted(invoices.mapped("amount_total")), [1770.0, 3540.0])
        self.assertEqual(tx.invoice_ids, invoices)
        self.assertFalse(order.invoice_ids - invoices)
        for invoice in invoices:
            self.assertAlmostEqual(invoice.amount_residual, 0.0)
        self.assertNotIn(DIFFERENCE_TEXT, self.order_messages(order))
