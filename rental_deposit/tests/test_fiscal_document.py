# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from odoo.addons.rental_deposit.models.rental_deposit import RentalDeposit

from .common import RentalDepositCommon, local


@tagged("post_install", "-at_install")
class TestFiscalDocument(RentalDepositCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # T22: L1 set to "fiscal document" by U-ACC
        cls._choose_legal_settings(cls.company, deposit="fiscal_document")

    def _tax_18(self):
        """A fictional 18 % sale tax, on the tax account of the chart."""
        model = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company.id),
                ("type_tax_use", "=", "sale"),
                ("amount_type", "=", "percent"),
            ],
            limit=1,
        )
        return model.copy({"name": "ITBIS ficticio 18 %", "amount": 18.0})

    def _so_a2(self):
        order = self._so_a()
        deposit = order.rental_deposit_id
        return (
            order,
            deposit,
            deposit.move_ids.filtered(lambda m: m.rental_deposit_role == "invoice"),
        )

    def test_t22_log_entry(self):
        """T22 (R33): the change of L1 is logged with U-ACC."""
        choice = self.env["rental.legal.choice"].search(
            [("company_id", "=", self.company.id), ("setting", "=", "deposit")],
            order="id desc",
            limit=1,
        )
        self.assertEqual(choice.value, "fiscal_document")
        self.assertEqual(choice.user_id, self.user_acc)

    def test_t22_deposit_invoice(self):
        """T22 (R97, R96): SO-A2 confirmed: a posted deposit invoice of
        10,000.00, its line on 21059000, no tax, no sale_line_ids, nothing
        received yet; the order's invoices do not include it."""
        order, deposit, invoice = self._so_a2()
        self.assertEqual(deposit.tax_treatment, "fiscal_document")
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.amount_total, 10000.0)
        self.assertEqual(invoice.partner_id, self.customer)
        self.assertEqual(invoice.invoice_origin, order.name)
        self.assertEqual(invoice.ref, deposit.name)
        line = invoice.invoice_line_ids
        self.assertEqual(line.account_id, self.deposit_account)
        self.assertEqual(line.product_id, self.company.rental_deposit_product_id)
        self.assertFalse(line.tax_ids)
        self.assertFalse(line.sale_line_ids)
        self.assertFalse(line.is_downpayment)
        self.assertEqual(line.rental_deposit_id, deposit)
        self.assertNotIn(invoice, order.invoice_ids)
        self.assertEqual(deposit.amount_received, 0.0)
        self.assertEqual(deposit.state, "requested")

    def test_t22_settle(self):
        """T22 (R91, R103): paid by bank, then settled on 2027-03-05 after a
        1,600.00 charge invoice: a credit note of 10,000.00 reversing the
        deposit invoice, on 21059000, reconciled 1,600 with the charge invoice
        and 8,400 with an outbound payment; fully reconciled."""
        order, deposit, invoice = self._so_a2()
        payment = self._register(deposit, journal=self.bank)
        self.assertEqual(invoice.payment_state in ("paid", "in_payment"), True)
        self.assertEqual(payment.rental_deposit_id, deposit)
        self.assertEqual(payment.rental_deposit_receipt_number, f"{deposit.name}-1")
        self.assertEqual(deposit.amount_received, 10000.0)
        self.assertEqual(deposit.state, "paid")
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)
        _charge, charge_invoice = self._charge_invoice(order)
        wizard = self._settle_wizard(deposit)
        self.assertEqual(wizard.line_ids.move_id, charge_invoice)
        self.assertFalse(wizard.difference_message)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-03-05 10:00")):
            wizard.action_confirm()
        credit_note = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "settlement"
        )
        self.assertEqual(credit_note.move_type, "out_refund")
        self.assertEqual(credit_note.reversed_entry_id, invoice)
        self.assertEqual(credit_note.amount_total, 10000.0)
        self.assertEqual(credit_note.invoice_line_ids.account_id, self.deposit_account)
        # "in_payment" until the refund is matched on a bank statement,
        # when the payment method uses an outstanding account.
        self.assertIn(credit_note.payment_state, ("paid", "in_payment"))
        self.assertEqual(credit_note.amount_residual, 0.0)
        # Paid by the credit note: Community calls it "reversed"
        self.assertEqual(charge_invoice.amount_residual, 0.0)
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 8400.0)
        self.assertTrue(
            refund.move_id.line_ids.filtered(
                lambda line: line.account_id.account_type == "asset_receivable"
            ).reconciled
        )
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 1600.0)
        self.assertEqual(deposit.amount_refunded, 8400.0)
        self.assertEqual(deposit.amount_held, 0.0)
        self.assertEqual(self._deposit_account_balance(deposit), 0.0)

    def test_t22_taxed_deposit_product(self):
        """T22 (R97): with an 18 % tax on the deposit product, the invoice
        total is 10,000.00: base 8,474.58, tax 1,525.42."""
        tax = self._tax_18()
        self.company.rental_deposit_product_id.taxes_id = [Command.set(tax.ids)]
        _order, _deposit, invoice = self._so_a2()
        self.assertEqual(invoice.amount_total, 10000.0)
        self.assertEqual(invoice.amount_untaxed, 8474.58)
        self.assertEqual(invoice.amount_tax, 1525.42)

    def test_r103_difference(self):
        """R103.4: when a localisation removes the tax from the settlement
        credit note, the difference is posted Dr 61099000 / Cr receivable, the
        wizard shows it before confirming, and the customer still gets back
        everything not applied."""
        tax = self._tax_18()
        self.company.rental_deposit_product_id.taxes_id = [Command.set(tax.ids)]
        order, deposit, _invoice = self._so_a2()
        self._register(deposit, journal=self.bank)
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)
        _charge, charge_invoice = self._charge_invoice(order)

        def without_tax(self, credit_note, date):
            credit_note.invoice_line_ids.tax_ids = [Command.clear()]
            return credit_note

        def difference(self, date):
            return 1525.42

        with (
            patch.object(
                RentalDeposit, "_rental_deposit_prepare_credit_note", without_tax
            ),
            patch.object(
                RentalDeposit, "_rental_deposit_settlement_difference", difference
            ),
        ):
            wizard = self._settle_wizard(deposit)
            self.assertRegex(
                wizard.difference_message,
                r"Difference borne by the company: .*1[,.]525[.,]42",
            )
            wizard.journal_id = self.bank
            with freeze_time(local("2027-03-05 10:00")):
                wizard.action_confirm()
        credit_note = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "settlement"
        )
        self.assertEqual(credit_note.amount_total, 8474.58)
        entry = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "difference"
        )
        dr = entry.line_ids.filtered("debit")
        self.assertEqual((dr.account_id, dr.debit), (self.difference_account, 1525.42))
        self.assertEqual(deposit.amount_difference, 1525.42)
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 8400.0)
        self.assertEqual(charge_invoice.amount_residual, 0.0)
        self.assertEqual(deposit.state, "settled")
        # "in_payment" until the refund is matched on a bank statement,
        # when the payment method uses an outstanding account.
        self.assertIn(credit_note.payment_state, ("paid", "in_payment"))
        self.assertEqual(credit_note.amount_residual, 0.0)

    def test_r103_difference_account_required(self):
        """R103.4: the differences account is required in that case."""
        self.company.rental_deposit_difference_account_id = False
        order, deposit, _invoice = self._so_a2()
        self._register(deposit, journal=self.bank)
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)

        def half(self, credit_note, date):
            self._rental_deposit_set_total(credit_note, 5000.0)
            return credit_note

        with (
            patch.object(RentalDeposit, "_rental_deposit_prepare_credit_note", half),
            self.assertRaises(UserError),
        ):
            self._settle(deposit, journal=self.bank)
        self.assertEqual(deposit.state, "paid")

    def test_r97_required_changes(self):
        """R97, R89: an increase makes a second invoice, a decrease a credit
        note."""
        order, deposit, invoice = self._so_a2()
        order.with_user(self.user_mgr).write(
            {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 12000.0}
        )
        invoices = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "invoice"
        )
        self.assertEqual(len(invoices), 2)
        self.assertEqual((invoices - invoice).amount_total, 2000.0)
        order.with_user(self.user_mgr).write({"rental_deposit_fixed": 9000.0})
        decrease = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "decrease"
        )
        self.assertEqual(decrease.move_type, "out_refund")
        self.assertEqual(decrease.amount_total, 3000.0)
        self.assertEqual(deposit.amount_required, 9000.0)
        self.assertEqual(deposit.amount_received, 0.0)
        self.assertEqual(deposit.amount_outstanding, 9000.0)

    def test_r106_cancel_cancels_invoice(self):
        """R106: under "fiscal document", cancelling the order cancels the
        unpaid deposit invoice."""
        order, deposit, invoice = self._so_a2()
        order._action_cancel()
        self.assertEqual(deposit.state, "cancel")
        self.assertEqual(invoice.state, "cancel")
