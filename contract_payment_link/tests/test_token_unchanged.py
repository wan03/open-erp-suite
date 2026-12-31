# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #247: with this module installed, a contract charged to its saved
payment method (contract_payment_token, specs/contract_recurring_revenue.md
R24-R35) behaves as before. Contract CA of contract_payment_token's shared
data is charged automatically; here it gets a token of the test provider."""

from odoo.tests import tagged

from .common import ContractLinkCommon


@tagged("post_install", "-at_install")
class TestTokenUnchanged(ContractLinkCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.token = cls._dummy_token(cls.alfa)
        cls.ca.payment_token_id = cls.token

    def _no_link_mail(self, mails):
        subjects = " ".join(m.subject or "" for m in mails).lower()
        self.assertNotIn("ready to pay", subjects)
        self.assertNotIn("lista para pagar", subjects)
        self.assertNotIn("recordatorio", subjects)

    def test_token_scheduled_charge_paid(self):
        """CRR R24, R25, R28: the scheduled invoice is charged to the token
        and paid; no link is sent."""
        self.assertFalse(self.ca.charge_by_link)
        invoice = self._may_invoice()
        attempt = self.attempts()
        self.assertEqual(attempt.charge_mode, "token")
        with self._provider_answers("done"):
            mails = self.charge_job("2026-05-01 08:00:00")
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(attempt.token_id, self.token)
        self.assertEqual(attempt.transaction_id.operation, "offline")
        self.assertFalse(attempt.payment_link)
        self.assertEqual(self._transactions(invoice), attempt.transaction_id)
        self._no_link_mail(mails)

    def test_token_declined_retry(self):
        """CRR R29, R30: a declined charge is retried with the token, the
        customer gets the retry email, and no link."""
        self._may_invoice()
        with self._provider_answers("error"):
            mails = self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "declined")
        self.assertEqual(attempt.next_retry_date, self.dt("2026-05-04 08:00:00"))
        self.assertEqual(len(self.mails_to(mails, "compras@alfa.test")), 1)
        self._no_link_mail(mails)
        with self._provider_answers("done"):
            self.charge_job("2026-05-04 09:00:00")
        retry = self.attempts()[1:]
        self.assertEqual(retry.origin, "retry")
        self.assertEqual(retry.charge_mode, "token")
        self.assertEqual(retry.outcome, "paid")

    def test_token_pending_then_done(self):
        """CRR R28 pending: a pending charge becomes paid when the provider
        confirms it, not when a link would."""
        self._may_invoice()
        with self._provider_answers("pending"):
            self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "pending")
        tx = attempt.transaction_id
        with self._provider_answers("done"):
            tx._set_done()
            tx._post_process()
        self.assertEqual(attempt.outcome, "paid")

    def test_token_declined_never_unpaid(self):
        """R126 applies to link attempts only: the follow-up job leaves
        declined token attempts as they are and sends no reminder."""
        self.company.contract_charge_retries = 0
        self._may_invoice()
        with self._provider_answers("error"):
            self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertTrue(attempt.is_last)
        mails = self.followup("2026-05-20 08:00:00")
        self.assertEqual(attempt.outcome, "declined")
        self.assertTrue(self.ca.charge_failing)
        self._no_link_mail(mails)
        self.assertFalse(self.mails_to(mails, "compras@alfa.test"))

    def test_token_manual_charge_and_resume(self):
        """CRR R31, R32: the invoice's manual charge and a resume queue token
        attempts."""
        invoice = self._may_invoice()
        invoice.action_post()
        self.attempts().sudo().unlink()
        invoice.invalidate_recordset()
        invoice.with_user(self.laura).action_contract_charge()
        self.assertEqual(self.attempts().charge_mode, "token")
        self.attempts().sudo().unlink()
        self.ca._charge_put_on_hold("Prueba")
        self.ca._charge_resume()
        self.assertEqual(self.attempts().origin, "resume")
        self.assertEqual(self.attempts().charge_mode, "token")
        with self._provider_answers("done"):
            self.charge_job("2026-05-01 08:00:00")
        self.assertEqual(self.attempts().outcome, "paid")

    def test_token_contract_has_no_link_button(self):
        """R128: the send-link button is for contracts paid by link only."""
        self._may_invoice()
        self.assertFalse(self.ca.charge_by_link)
        arch = self.env["contract.contract"].get_view(
            self.env.ref("contract.contract_contract_customer_form_view").id
        )["arch"]
        self.assertIn('name="action_charge_send_link"', arch)
        self.assertIn("not charge_by_link", arch)
