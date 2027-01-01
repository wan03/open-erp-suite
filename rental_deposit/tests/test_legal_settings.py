# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestLegalSettings(RentalDepositCommon):
    def test_t24_l1_needed(self):
        """T24 (R30): without L1, confirming a rental order with a GEN deposit
        is refused with R30's message naming the setting and the company."""
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_deposit": False}
        )
        order = self._quotation()
        with self.assertRaises(UserError) as error:
            self._confirm(order)
        self.assertEqual(
            str(error.exception),
            "«Security deposits when collected» has not been chosen yet in the "
            f"rental settings of {self.company.name}. Only an accounting "
            "administrator can choose it.",
        )
        self.assertFalse(order.rental_deposit_id)

    def test_t24_no_deposit_no_setting(self):
        """R30, R2: an order that needs no deposit does not need L1."""
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_deposit": False}
        )
        self._set_deposit_rule(self.gen, "none", 0.0)
        order = self._so_a()
        self.assertEqual(order.state, "sale")
        self.assertFalse(order.rental_deposit_id)

    def test_t24_snapshot(self):
        """T24 (R32): a deposit created before a change of L1 keeps
        "guarantee"; a new one takes the new value."""
        first = self._so_a().rental_deposit_id
        self._choose_legal_settings(self.company, deposit="fiscal_document")
        self.assertEqual(first.tax_treatment, "guarantee")
        payment = self._register(first)
        self.assertEqual(payment.destination_account_id, self.deposit_account)
        second = self._so_a().rental_deposit_id
        self.assertEqual(second.tax_treatment, "fiscal_document")
