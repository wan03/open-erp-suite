# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import ReceiptMatchCommon


@tagged("post_install", "-at_install")
class TestReceiptMatchTour(ReceiptMatchCommon, HttpCase):
    def test_21_release_journey(self):
        """Test 21 (R32, R33, R34, R35, R36): Marta filters the held bills,
        opens H, reads the Receipt check tab and releases the hold."""
        _po, bill = self._make_h()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.start_tour(
            "/odoo/action-account.action_move_in_invoice_type",
            "account_bill_receipt_match_tour",
            login=self.marta.login,
        )
        self.env.invalidate_all()
        self.assertEqual(bill.receipt_check_state, "released")
        self.assertEqual(bill.receipt_release_user_id, self.marta)
