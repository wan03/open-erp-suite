# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 10 and 11 of specs/payment_crypto_treasury.md:
paying a vendor bill and refunding a credit note in coins (M1)."""

from odoo.tests import Form, tagged

from .common import CryptoLedgerCommon


@tagged("post_install", "-at_install")
class TestPayments(CryptoLedgerCommon):
    def pay_wizard(self, move, **values):
        action = (
            move.action_crypto_pay()
            if move.move_type == "in_invoice"
            else move.action_crypto_refund()
        )
        form = Form(self.env[action["res_model"]].with_context(**action["context"]))
        for name, value in values.items():
            setattr(form, name, value)
        return form

    def test_10_pay_bill(self):
        """Test 10 (R36, R38, W7): "Pagar con criptoactivos" posts a Community
        payment on CRPG, reconciles it with the bill, and posts W7's two
        entries."""
        self.make_policy()
        l2 = self.receipt(
            self.p_usdt_b, "247.500000", 15097.50, "2027-01-15 14:00:00"
        ).created_lot_ids
        bill = self.invoice("in_invoice", self.supplier, 200.00, "2027-02-01")
        self.assertTrue(bill.crypto_can_pay)
        form = self.pay_wizard(
            bill,
            place_id=self.p_usdt_b,
            time=self.utc("2027-02-10 15:00:00"),
            price_text="1.000000",
        )
        self.assertEqual(form.amount, 200.00)
        self.assertEqual(form.quantity_text, "200.000000")
        form.fee_text = "1.000000"
        self.assertIn("12,400.00", form.preview_html)
        self.assertIn("12,200.00", form.preview_html)
        self.assertIn("61.00", form.preview_html)
        wizard = form.save()
        wizard.action_post()
        payment_mv, fee = wizard.movement_ids.sorted("id")
        self.assertEqual(
            (payment_mv.kind, fee.kind), ("supplier_payment", "network_fee")
        )
        payment = self.env["account.payment"].search(
            [("partner_id", "=", self.supplier.id)]
        )
        self.assertEqual(payment.journal_id.code, "CRPG")
        self.assertEqual(payment.journal_id.type, "bank")
        self.assertEqual(payment.amount, 200.00)
        self.assertEqual(payment.currency_id, self.usd)
        self.assertEqual(bill.payment_state, "paid")
        self.assertEntry(
            payment_mv.move_id,
            [
                ("2109.01", 12400.00, 0.0, 200.00),
                ("1105.03", 0.0, 12200.00, None),
                ("4201.01", 0.0, 200.00, None),
            ],
        )
        self.assertEntry(
            fee.move_id,
            [
                ("6201.02", 62.00, 0.0, None),
                ("1105.03", 0.0, 61.00, None),
                ("4201.01", 0.0, 1.00, None),
            ],
        )
        outstanding = payment.move_id.line_ids.filtered(
            lambda line: line.account_id == self.acc_out_payments
        )
        self.assertTrue(outstanding.reconciled)
        self.assertEqual(
            (l2.remaining_display, l2.remaining_cost), ("46.500000", 2836.50)
        )
        self.assertEqual(payment_mv.document_ref, bill)
        self.assertLedgerAgrees()

    def w6_start(self):
        receipt = self.receipt(
            self.p_btc_w, "0.00300000", 9150.00, "2027-01-15 14:00:00", self.customer
        )
        credit_note = self.invoice("out_refund", self.customer, 50.00, "2027-02-05")
        return receipt, credit_note

    def test_11a_refund_document_amount(self):
        """Test 11 (a) (R37, W6 a): refund of the document amount at today's
        price, with a network fee."""
        self.make_policy()
        __, credit_note = self.w6_start()
        self.assertTrue(credit_note.crypto_can_refund)
        form = self.pay_wizard(
            credit_note,
            place_id=self.p_btc_w,
            time=self.utc("2027-02-05 15:00:00"),
            price_text="40000.00",
        )
        self.assertEqual(form.refund_mode, "document_amount")
        self.assertEqual(form.quantity_text, "0.00125000")
        form.fee_text = "0.00000500"
        wizard = form.save()
        wizard.action_post()
        refund, fee = wizard.movement_ids.sorted("id")
        self.assertEqual(refund.kind, "refund")
        payment = self.env["account.payment"].search(
            [("partner_id", "=", self.customer.id)]
        )
        self.assertEqual((payment.amount, payment.payment_type), (50.00, "outbound"))
        self.assertEqual(credit_note.payment_state, "paid")
        self.assertEntry(
            refund.move_id,
            [
                ("2109.01", 3100.00, 0.0, 50.00),
                ("6201.01", 712.50, 0.0, None),
                ("1105.01", 0.0, 3812.50, None),
            ],
        )
        self.assertEntry(
            fee.move_id,
            [
                ("6201.02", 12.40, 0.0, None),
                ("6201.01", 2.85, 0.0, None),
                ("1105.01", 0.0, 15.25, None),
            ],
        )
        self.assertLedgerAgrees()

    def test_11b_refund_same_quantity(self):
        """Test 11 (b) (R37, R47, W6 b): the same quantity the customer
        paid; the rest of the credit note is written off to 4201.04."""
        self.make_policy()
        receipt, credit_note = self.w6_start()
        form = self.pay_wizard(
            credit_note,
            place_id=self.p_btc_w,
            time=self.utc("2027-02-05 15:00:00"),
            price_text="40000.00",
            refund_mode="same_quantity",
        )
        form.receipt_movement_id = receipt
        self.assertEqual(form.quantity_text, "0.00300000")
        form.quantity_text = "0.00100000"
        form.settle_in_full = True
        wizard = form.save()
        wizard.action_post()
        refund = wizard.movement_ids
        payment = self.env["account.payment"].search(
            [("partner_id", "=", self.customer.id)]
        )
        self.assertEqual(payment.amount, 40.00)
        writeoff = payment.move_id.line_ids.filtered(
            lambda line: line.account_id == self.acc_refund_diff
        )
        self.assertEqual((writeoff.credit, writeoff.amount_currency), (620.00, -10.00))
        self.assertEqual(credit_note.payment_state, "paid")
        self.assertEntry(
            refund.move_id,
            [
                ("2109.01", 2480.00, 0.0, 40.00),
                ("6201.01", 570.00, 0.0, None),
                ("1105.01", 0.0, 3050.00, None),
            ],
        )
        self.assertLedgerAgrees()

    def test_11c_partial_payment(self):
        """R36: a fair value lower than the amount due leaves the bill
        partly paid; a higher one pays the amount due and the extra value
        is a gain or loss of the same entry."""
        self.make_policy()
        self.receipt(self.p_usdt_b, "247.500000", 15097.50, "2027-01-15 14:00:00")
        bill = self.invoice("in_invoice", self.supplier, 200.00, "2027-02-01")
        form = self.pay_wizard(
            bill,
            place_id=self.p_usdt_b,
            time=self.utc("2027-02-10 15:00:00"),
            price_text="1.000000",
        )
        form.quantity_text = "150.000000"
        form.save().action_post()
        self.assertEqual(bill.payment_state, "partial")
        self.assertEqual(bill.amount_residual, 50.00)
        form = self.pay_wizard(
            bill,
            place_id=self.p_usdt_b,
            time=self.utc("2027-02-10 16:00:00"),
            price_text="1.000000",
        )
        form.quantity_text = "60.000000"
        wizard = form.save()
        wizard.action_post()
        movement = wizard.movement_ids
        self.assertEqual(bill.payment_state, "paid")
        # 60 USDT worth 3,720.00 paid 3,100.00 due; carrying 60 × 61 = 3,660.00
        self.assertEqual(movement.fair_value, 3720.00)
        self.assertEqual(movement.proceeds, 3100.00)
        self.assertEqual(movement.book_gain, -560.00)
        self.assertLedgerAgrees()
