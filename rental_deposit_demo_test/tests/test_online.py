# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 23 of specs/rental_deposit_late_fee.md (R94-R96, R104):
a deposit paid online and returned through the provider's refund."""

from urllib.parse import urlsplit

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import JsonRpcException

from .common import RentalDepositDemoCommon


@tagged("post_install", "-at_install")
class TestOnline(RentalDepositDemoCommon):
    def test_t23_payment_link(self):
        """R94: the deposit's payment link asks for the outstanding amount,
        at most."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.state, "requested")
        wizard = (
            self.env["payment.link.wizard"]
            .with_user(self.user_mgr)
            .with_context(active_model="rental.deposit", active_id=deposit.id)
            .create({})
        )
        self.assertEqual(wizard.amount, 10000.0)
        self.assertEqual(wizard.amount_max, 10000.0)
        self.assertEqual(wizard.currency_id, deposit.currency_id)
        self.assertEqual(wizard.partner_id, deposit.partner_id)
        self.assertIn("/payment/pay?", wizard.link)
        self.assertIn(f"rental_deposit_id={deposit.id}", wizard.link)
        self.assertIn(f"access_token={deposit.access_token}", wizard.link)
        # After 4,000.00 in cash, the link asks for the rest.
        self._register(deposit, 4000.0)
        wizard = (
            self.env["payment.link.wizard"]
            .with_user(self.user_mgr)
            .with_context(active_model="rental.deposit", active_id=deposit.id)
            .create({})
        )
        self.assertEqual(wizard.amount, 6000.0)
        self.assertEqual(wizard.amount_max, 6000.0)

    def test_t23_payment_page(self):
        """R94: the link opens Community's payment page for the outstanding
        amount, with the company's providers, and the deposit's own
        transaction route."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        values, response = self._payment_page(deposit.payment_url)
        self.assertEqual(float(values["amount"]), 10000.0)
        self.assertEqual(
            values["transaction_route"], f"/rental/deposit/transaction/{deposit.id}"
        )
        self.assertEqual(values["access_token"], deposit.access_token)
        self.assertEqual(values["landing_route"], order.get_portal_url())
        self.assertIn(self.provider.id, values["provider_ids"])
        # A larger amount in the link is brought down to the outstanding one.
        values, response = self._payment_page(
            deposit._rental_deposit_payment_link(25000.0)
        )
        self.assertEqual(float(values["amount"]), 10000.0)
        # A wrong access token is refused.
        url = urlsplit(
            deposit.payment_url.replace(deposit.access_token, "not-the-token")
        )
        with self.assertLogs(level="WARNING"):
            response = self.url_open(f"{url.path}?{url.query}")
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(b"o_payment_form", response.content)

    def test_t23_paid_online(self):
        """R95, R96: the online payment is held on the deposit account,
        linked to the deposit, and never to the order."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        order_state = order.state
        order_invoices = order.invoice_ids
        tx = self._pay_online(deposit, 10000.0)
        self.assertEqual(tx.state, "done")
        self.assertTrue(tx.is_post_processed)
        self.assertTrue(tx.reference.startswith(deposit.name))
        self.assertEqual(tx.rental_deposit_id, deposit)
        self.assertFalse(tx.sale_order_ids)
        self.assertFalse(tx.invoice_ids)
        payment = tx.payment_id
        self.assertTrue(payment)
        self.assertEqual(payment.rental_deposit_id, deposit)
        self.assertEqual(payment.destination_account_id, self.deposit_account)
        self.assertEqual(payment.journal_id, self.bank)
        self.assertEqual(payment.amount, 10000.0)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_received, 10000.0)
        self.assertEqual(deposit.amount_held, 10000.0)
        self.assertEqual(self._deposit_account_balance(deposit), 10000.0)
        # The order is unchanged: no down payment, no new invoice.
        self.assertEqual(order.state, order_state)
        self.assertEqual(order.invoice_ids, order_invoices)
        self.assertFalse(order.transaction_ids)
        # R98: the receipt is numbered and attached.
        self.assertEqual(payment.rental_deposit_receipt_number, f"{deposit.name}-1")
        self.assertTrue(payment.rental_deposit_receipt_attachment_id)

    def test_r94_amount_checked(self):
        """R94: the transaction route refuses more than the outstanding
        amount, and a wrong access token."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        with (
            self.assertRaises(JsonRpcException),
            self.assertLogs(level="WARNING"),
        ):
            self._pay_online(deposit, 12000.0)
        with (
            self.assertRaises(JsonRpcException),
            self.assertLogs(level="WARNING"),
        ):
            self._pay_online(deposit, 1000.0, access_token="not-the-token")
        self.assertFalse(
            self.env["payment.transaction"]
            .sudo()
            .search([("rental_deposit_id", "=", deposit.id)])
        )

    def test_t23_two_payments_online(self):
        """A deposit paid in two online payments: partly, then fully."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._pay_online(deposit, 4000.0)
        self.assertEqual(deposit.state, "partial")
        self.assertEqual(deposit.amount_outstanding, 6000.0)
        self._pay_online(deposit, 6000.0)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(
            deposit.receipt_payment_ids.mapped("rental_deposit_receipt_number"),
            [f"{deposit.name}-1", f"{deposit.name}-2"],
        )

    def test_t23_refund_through_provider(self):
        """R104: settling with "Refund through the provider" refunds the
        original transaction; its payment goes out of the deposit account."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        tx = self._pay_online(deposit, 10000.0)
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)
        __, invoice = self._charge_invoice(order)
        wizard = self._settle_wizard(deposit)
        self.assertTrue(wizard.provider_refund_available)
        self.assertEqual(wizard.amount_refund, 8400.0)
        wizard.refund_via_provider = True
        wizard.action_confirm()
        deposit.invalidate_recordset()
        refund_tx = tx.child_transaction_ids
        self.assertEqual(len(refund_tx), 1)
        self.assertEqual(refund_tx.operation, "refund")
        self.assertEqual(refund_tx.amount, -8400.0)
        self.assertEqual(refund_tx.state, "done")
        self.assertEqual(refund_tx.rental_deposit_id, deposit)
        refund_payment = refund_tx.payment_id
        self.assertTrue(refund_payment)
        self.assertEqual(refund_payment.payment_type, "outbound")
        self.assertEqual(refund_payment.amount, 8400.0)
        self.assertEqual(refund_payment.destination_account_id, self.deposit_account)
        self.assertEqual(refund_payment.rental_deposit_id, deposit)
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 1600.0)
        self.assertEqual(deposit.amount_refunded, 8400.0)
        self.assertEqual(deposit.amount_held, 0.0)
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(self._deposit_account_balance(deposit), 0.0)

    def test_r104_provider_error(self):
        """R104: when the provider reports an error, the settlement is not
        done and the error is shown."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._pay_online(deposit, 10000.0)
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)
        self._charge_invoice(order)

        def refund_fails(tx):
            tx._set_error("Demo: the card issuer refused the refund.")

        self.patch(
            self.registry["payment.transaction"], "_send_refund_request", refund_fails
        )
        wizard = self._settle_wizard(deposit)
        wizard.refund_via_provider = True
        # Like a request, the failed settlement is rolled back as a whole.
        with self.assertRaises(UserError) as error:
            wizard.action_confirm()
        self.assertIn("card issuer refused", str(error.exception))
        deposit.invalidate_recordset()
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_held, 10000.0)
        self.assertFalse(deposit.application_ids)

    def test_t23_paid_online_fiscal_document(self):
        """R95: under "fiscal document" the transaction pays the deposit
        invoice, still never the order."""
        self._choose_legal_settings(self.company, deposit="fiscal_document")
        order = self._so_a()
        deposit = order.rental_deposit_id
        deposit_invoice = deposit.move_ids
        self.assertEqual(len(deposit_invoice), 1)
        tx = self._pay_online(deposit, 10000.0)
        self.assertEqual(tx.invoice_ids, deposit_invoice)
        self.assertFalse(tx.sale_order_ids)
        self.assertEqual(tx.payment_id.rental_deposit_id, deposit)
        self.assertEqual(deposit_invoice.amount_residual, 0.0)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_held, 10000.0)
        self.assertEqual(self._deposit_account_balance(deposit), 10000.0)
        self.assertFalse(order.invoice_ids)
