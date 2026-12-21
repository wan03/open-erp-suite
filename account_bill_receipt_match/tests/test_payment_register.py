# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import ReceiptMatchCommon


@tagged("post_install", "-at_install")
class TestPaymentRegister(ReceiptMatchCommon):
    def setUp(self):
        super().setUp()
        self.po_h, self.bill_h = self._make_h()
        self.po_m = self._create_po([(self.p1, 10, 410.0)])
        self._receive(self.po_m, 10)
        self.bill_m = self._create_bill(self.po_m)
        self._end_transaction()

    def test_03_register_payment(self):
        """Test 3 (R25, R26, R27, R28, R30): a held bill cannot be paid through
        payment registration; matched bills pay as usual."""
        self.assertEqual(self.bill_h.receipt_check_state, "hold")
        self.assertEqual(self.bill_m.receipt_check_state, "matched")

        with self.assertRaisesRegex(UserError, self.bill_h.name):
            self.bill_h.with_user(self.luis).action_register_payment()

        payments_before = self.env["account.payment"].search([])
        with self.assertRaisesRegex(UserError, self.bill_h.name) as error:
            (self.bill_h + self.bill_m).with_user(
                self.luis
            ).action_force_register_payment()
        self.assertNotIn(self.bill_m.name, str(error.exception))
        self.assertIn("more than has been received", str(error.exception))
        self.assertEqual(self.env["account.payment"].search([]), payments_before)
        self.assertFalse(self.bill_m.matched_payment_ids)

        # R27: a matched bill opens the wizard and is paid.
        action = self.bill_m.with_user(self.luis).action_register_payment()
        self.assertEqual(action["res_model"], "account.payment.register")
        wizard = Form.from_action(self.env(user=self.luis), action).save()
        wizard._create_payments()
        self.assertIn(self.bill_m.payment_state, ("paid", "in_payment"))

        # R26: from journal items.
        payable = self.bill_h.line_ids.filtered(
            lambda line: line.account_type == "liability_payable"
        )
        with self.assertRaisesRegex(UserError, self.bill_h.name):
            self.env["account.payment.register"].with_user(self.luis).with_context(
                active_model="account.move.line", active_ids=payable.ids
            ).create({})
        with self.assertRaisesRegex(UserError, self.bill_h.name):
            payable.with_user(self.luis).action_register_payment()

        # R28: Community's manual block is independent of the receipt check.
        po_m2 = self._create_po([(self.p1, 5, 410.0)])
        self._receive(po_m2, 5)
        bill_m2 = self._create_bill(po_m2)
        self._end_transaction()
        bill_m2.action_toggle_block_payment()
        self._end_transaction()
        self.assertEqual(bill_m2.payment_state, "blocked")
        self.assertEqual(bill_m2.receipt_check_state, "matched")
        self.assertEqual(self.bill_h.payment_state, "not_paid")

    def test_03b_released_bill_pays(self):
        """R27, R28: releasing the hold does not lift a manual block, and a
        released bill opens the wizard."""
        self.bill_h.action_toggle_block_payment()
        self.bill_h.with_user(self.marta)._receipt_release("Nota de crédito pendiente.")
        self._end_transaction()
        self.assertEqual(self.bill_h.receipt_check_state, "released")
        self.assertEqual(self.bill_h.payment_state, "blocked")
        with self.assertRaisesRegex(UserError, "blocked"):
            self.bill_h.action_register_payment()
        self.bill_h.action_toggle_block_payment()
        action = self.bill_h.action_register_payment()
        self.assertEqual(action["res_model"], "account.payment.register")

    def test_29_reconcile_not_blocked(self):
        """R29: a payment made from the Payments menu can still be reconciled
        with a held bill; the hold controls payment proposals only."""
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.vendor.id,
                "amount": self.bill_h.amount_total,
                "journal_id": self.company_data["default_journal_bank"].id,
            }
        )
        payment.action_post()
        lines = (self.bill_h.line_ids + payment.move_id.line_ids).filtered(
            lambda line: line.account_type == "liability_payable"
            and not line.reconciled
        )
        lines.reconcile()
        self._end_transaction()
        self.assertIn(self.bill_h.payment_state, ("paid", "in_payment"))
        self.assertEqual(self.bill_h.receipt_check_state, "hold")
