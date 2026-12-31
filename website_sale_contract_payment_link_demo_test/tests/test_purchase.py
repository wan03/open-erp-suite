# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import date

from odoo.tests import tagged

from odoo.addons.contract_payment_token.tests.common import ATTEMPT

from .common import NO_TOKEN_MESSAGE, ShopContractLinkDemoCommon


@tagged("post_install", "-at_install")
class TestLinkPurchase(ShopContractLinkDemoCommon):
    def setUp(self):
        super().setUp()
        self.transfer = self._wire_transfer_provider()

    def link_attempts(self, contract):
        return self.env[ATTEMPT].search([("contract_id", "=", contract.id)])

    def test_100_paid_by_wire_transfer(self):
        """R133, R135 (acceptance test 100): CT1's product paid by wire transfer.
        While the transfer is pending there is no contract; once it is done the
        contract is paid by link, has no payment method, its first invoice is
        paid, and no message about a missing payment method is posted. The next
        period's invoice is then sent by link (R121, R122)."""
        self.provider.is_published = False
        with self.at("2026-12-01 12:00:00"):
            order = self._website_order([(self.plan_enlace, 1)])
            tx = self.pay(order, provider=self.transfer)
        self.assertFalse(tx.tokenize)
        self.assertEqual(tx.state, "pending")
        # R135: a payment still being confirmed creates no contract.
        self.assertFalse(self.contracts(order))
        self.assertNotEqual(order.state, "sale")
        # The transfer is confirmed the next day, in another request.
        self.env.invalidate_all()
        with self.at("2026-12-02 10:00:00"):
            tx._set_done()
            tx._post_process()
        self.assertEqual(order.state, "sale")
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertEqual(contract.contract_template_id, self.ct1)
        self.assertEqual(contract.partner_id, self.alfa)
        # R133
        self.assertTrue(contract.charge_by_link)
        self.assertFalse(contract.charge_automatically)
        self.assertFalse(contract.payment_token_id)
        self.assertNotIn(NO_TOKEN_MESSAGE, self.messages(contract))
        # R135: the first invoice, of the day the payment confirmed, is paid.
        line = contract.contract_line_ids
        self.assertEqual(line.date_start, date(2026, 12, 2))
        invoice = self.contract_invoice(contract)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.invoice_date, date(2026, 12, 2))
        self.assertAlmostEqual(invoice.amount_total, 1770.0)
        self.assertAlmostEqual(invoice.amount_residual, 0.0)
        self.assertIn(invoice, tx.invoice_ids)
        self.assertFalse(order.invoice_ids - invoice)
        # The first invoice is paid at checkout: no payment link for it.
        self.assertFalse(self.link_attempts(contract))

        # Continued: the renewal, the next scheduled invoicing and the charge
        # job of contract_payment_link send the next invoice by link.
        with self.at("2026-12-03 06:00:00"):
            self.env["contract.line"].cron_renew_contract_line()
        self.invoice_job("2027-01-02 06:00:00")
        second = contract._get_related_invoices() - invoice
        self.assertEqual(len(second), 1)
        mails = self.charge_job("2027-01-02 08:00:00")
        attempt = self.link_attempts(contract)
        self.assertEqual(attempt.invoice_id, second)
        self.assertEqual(attempt.charge_mode, "link")
        self.assertEqual(attempt.outcome, "link_sent")
        self.assertTrue(self.mails_to(mails, self.alfa.email))
        self.assertFalse(attempt.transaction_id.token_id)

    def test_r132_r133_demo_card_not_saved(self):
        """R132, R133, R135: CT1's product paid at once with the demo provider,
        which can save payment methods. Saving is not compulsory, so nothing is
        saved; the contract is paid by link, without a payment method and
        without the message about a missing one."""
        order = self._website_order([(self.plan_enlace, 1)])
        tx = self.pay(order)
        self.assertEqual(tx.state, "done")
        self.assertFalse(tx.tokenize)
        self.assertFalse(tx.token_id)
        contract = self.contracts(order)
        self.assertTrue(contract.charge_by_link)
        self.assertFalse(contract.charge_automatically)
        self.assertFalse(contract.payment_token_id)
        self.assertNotIn(NO_TOKEN_MESSAGE, self.messages(contract))
        self.assertAlmostEqual(self.contract_invoice(contract).amount_residual, 0.0)

    def test_r133_mixed_cart(self):
        """R132, R133: CT1's product and an auto-charged product in one cart
        paid with the demo card. The payment method is saved; only the
        auto-charged contract keeps it, the link-paid contract stays in link
        mode."""
        order = self._website_order([(self.plan_enlace, 1), (self.plan_mensual, 1)])
        tx = self.pay(order)
        self.assertTrue(tx.token_id)
        contracts = self.contracts(order)
        self.assertEqual(len(contracts), 2)
        by_link = contracts.filtered("charge_by_link")
        charged = contracts - by_link
        self.assertEqual(by_link.contract_template_id, self.ct1)
        self.assertFalse(by_link.charge_automatically)
        self.assertFalse(by_link.payment_token_id)
        self.assertNotIn(NO_TOKEN_MESSAGE, self.messages(by_link))
        self.assertTrue(charged.charge_automatically)
        self.assertEqual(charged.payment_token_id, tx.token_id)
        for contract in contracts:
            self.assertAlmostEqual(
                self.contract_invoice(contract).amount_residual, 0.0
            )
