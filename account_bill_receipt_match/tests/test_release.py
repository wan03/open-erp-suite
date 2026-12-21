# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import ReceiptMatchCommon

REASON = "El proveedor emitirá nota de crédito por 10 sacos."


@tagged("post_install", "-at_install")
class TestRelease(ReceiptMatchCommon):
    def _release(self, bill, reason=REASON, user=None):
        action = bill.with_user(user or self.marta).action_receipt_release_open()
        self.assertEqual(action["res_model"], "account.bill.receipt.release")
        form = Form.from_action(self.env(user=user or self.marta), action)
        form.reason = reason
        form.save().action_confirm()
        self._end_transaction()

    def test_12_release(self):
        """Test 12 (R15, R16, R17, R18, R19, R20, R35, R40): release with a
        reason, withdrawn when the excess grows, and put back by hand."""
        po, bill = self._make_h()
        line = self._checked_line(bill)
        self.assertEqual(bill.receipt_check_state, "hold")

        # R40: the group is implied by accounting administrators only.
        group = self.env.ref("account_bill_receipt_match.group_receipt_hold_release")
        self.assertTrue(self.marta.has_group(group.get_external_id()[group.id]))
        self.assertFalse(self.luis.has_group(group.get_external_id()[group.id]))
        self.assertEqual(
            group.all_implied_by_ids - group,
            self.env.ref("account.group_account_manager")
            | self.env.ref("account.group_account_manager").all_implied_by_ids,
        )

        # As Luis: no button, no release, no write of the release data.
        bill_luis = bill.with_user(self.luis)
        arch = bill_luis.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertNotIn("action_receipt_release_open", arch)
        self.assertNotIn("action_receipt_hold_again", arch)
        # R41: but the state, the banner and the tab are there.
        self.assertIn("receipt_hold_banner", arch)
        self.assertIn('name="receipt_check_state"', arch)
        self.assertIn("receipt_check_tab", arch)
        with self.assertRaises(AccessError):
            bill_luis.action_receipt_release_open()
        with self.assertRaises(AccessError):
            bill_luis._receipt_release(REASON)
        with self.assertRaises(AccessError):
            bill_luis.write({"receipt_release_reason": "Pagar igual."})
        with self.assertRaises(AccessError):
            bill.write({"receipt_release_reason": "Pagar igual."})
        with self.assertRaises(AccessError):
            line.write({"receipt_released_qty": 10.0})

        # As Marta: the button is there; a blank reason is refused.
        arch = bill.with_user(self.marta).get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn("action_receipt_release_open", arch)
        with self.assertRaises(UserError):
            self._release(bill, reason=" ")
        self.assertEqual(bill.receipt_check_state, "hold")

        notes_before = self._notes(bill)
        self._release(bill)
        self.assertEqual(bill.receipt_check_state, "released")
        self.assertEqual(line.receipt_released_qty, 10.0)
        self.assertEqual(bill.receipt_release_user_id, self.marta)
        self.assertEqual(bill.receipt_release_reason, REASON)
        self.assertTrue(bill.receipt_release_date)
        self.assertIn(REASON, bill.receipt_release_banner)
        self.assertIn("Marta Contraloría", bill.receipt_release_banner)
        self.assertFalse(self._open_activities(bill))
        new_notes = self._notes(bill) - notes_before
        self.assertEqual(len(new_notes), 1)
        self.assertIn(REASON, str(new_notes.body))
        action = bill.with_user(self.luis).action_register_payment()
        self.assertEqual(action["res_model"], "account.payment.register")

        # R17: a return makes the excess grow beyond the release.
        notes_before = self._notes(bill)
        self._return(po, 5)
        self._end_transaction()
        self.assertEqual(line.receipt_excess_qty, 15.0)
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertFalse(bill.receipt_release_reason)
        self.assertFalse(bill.receipt_release_user_id)
        self.assertFalse(bill.receipt_release_date)
        self.assertEqual(line.receipt_released_qty, 0.0)
        new_notes = self._notes(bill) - notes_before
        self.assertEqual(len(new_notes), 1)
        self.assertIn("withdrawn because the excess grew", str(new_notes.body))
        self.assertEqual(self._open_activities(bill).user_id, self.ana)

        # R19: release again, then Hold again.
        self._release(bill)
        self.assertEqual(bill.receipt_check_state, "released")
        with self.assertRaises(AccessError):
            bill.with_user(self.luis).action_receipt_hold_again()
        bill.with_user(self.marta).action_receipt_hold_again()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertFalse(bill.receipt_release_reason)
        self.assertFalse(bill.receipt_release_user_id)
        self.assertFalse(bill.receipt_release_date)
        self.assertEqual(line.receipt_released_qty, 0.0)
        self.assertIn("put back by Marta Contraloría", str(self._notes(bill)[0].body))

    def test_13_reset_clears_release(self):
        """Test 13 (R18): a reset to draft ends the release."""
        _po, bill = self._make_h()
        self._release(bill)
        self.assertEqual(bill.receipt_check_state, "released")
        bill.button_draft()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "none")
        self.assertFalse(bill.receipt_release_reason)
        self.assertFalse(bill.receipt_release_user_id)
        self.assertFalse(bill.receipt_release_date)
        self.assertFalse(any(bill.line_ids.mapped("receipt_released_qty")))
        bill.action_post()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(len(self._open_activities(bill)), 1)

    def test_12b_release_only_on_hold(self):
        """R15, R35: release is offered on held bills only, one bill at a time."""
        po = self._create_po([(self.p1, 10, 410.0)])
        self._receive(po, 10)
        bill = self._create_bill(po)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        with self.assertRaises(UserError):
            bill.with_user(self.marta).action_receipt_release_open()
        with self.assertRaises(UserError):
            bill.with_user(self.marta).action_receipt_hold_again()
