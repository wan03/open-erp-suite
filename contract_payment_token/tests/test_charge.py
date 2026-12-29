# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 20 and R25 steps 1 to 3 of
specs/contract_recurring_revenue.md (section D, the charge flow): the steps
that end before a payment provider is used. The charges themselves are tested
in contract_payment_token_demo_test."""

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import ContractChargeCommon


@tagged("post_install", "-at_install")
class TestChargeFlow(ContractChargeCommon):
    def test_20_posting_failure(self):
        """Test 20 (R25 step 2): a posting error leaves the invoice in draft and
        the attempt not attempted."""
        invoice = self._may_invoice()
        move_class = type(self.env["account.move"])
        original = move_class.action_post

        # The error a localisation's posting checks would raise (R25 step 2).
        posting_error = "Prueba de contabilización"

        def failing_post(moves):
            if invoice in moves:
                raise UserError(posting_error)
            return original(moves)

        with patch.object(move_class, "action_post", failing_post):
            self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(attempt.outcome, "not_attempted")
        self.assertEqual(attempt.reason, "Prueba de contabilización")
        self.assertTrue(self.activities())
        self.assertFalse(self._transactions(invoice))
        self.assertFalse(attempt.next_retry_date)

    def test_25_cancelled_and_paid_invoices(self):
        """R25 steps 1 and 3: a cancelled invoice and an invoice with nothing
        due are not charged."""
        invoice = self._may_invoice()
        invoice.button_cancel()
        self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "cancelled")
        self.assertEqual(attempt.reason, "invoice cancelled")
        # Nothing to charge.
        self.invoice_job("2026-06-01 06:00:00")
        june = self.invoices() - invoice
        june.action_post()
        self._register_payment(june)
        self.charge_job("2026-06-01 08:00:00")
        self.assertEqual(self.attempts(invoice=june).outcome, "cancelled")
        self.assertEqual(self.attempts(invoice=june).reason, "nothing to charge")
        self.assertFalse(self._transactions(june))
