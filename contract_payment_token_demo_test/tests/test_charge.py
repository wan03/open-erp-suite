# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 10-14, 17-19 and 21-23 of
specs/contract_recurring_revenue.md (section D, the charge flow), with the demo
provider."""

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ContractChargeDemoCommon

ATTEMPT_LOGGER = "odoo.addons.contract_payment_token.models.contract_charge_attempt"


@tagged("post_install", "-at_install")
class TestChargeFlow(ContractChargeDemoCommon):
    def test_10_scheduled_invoice_is_charged(self):
        """Test 10 (R19, R23, R24, R25, R28, R36): the scheduled invoice is queued,
        then posted, charged, paid and sent. Payments are booked as Community
        books them (issue #199, see common.py)."""
        # R19: the template's option came over when the template was chosen.
        self.assertTrue(self.ca.charge_automatically)
        invoice = self._may_invoice()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.amount_total, 3540.0)
        self.assertEqual(str(invoice.invoice_date), "2026-05-01")
        attempt = self.attempts()
        self.assertEqual(len(attempt), 1)
        self.assertEqual(attempt.outcome, "queued")
        self.assertEqual(attempt.attempt_number, 1)
        self.assertEqual(attempt.origin, "scheduled")
        self.assertEqual(attempt.invoice_id, invoice)
        self.assertEqual(attempt.company_id, self.company)
        self.assertFalse(self._transactions(invoice))

        mails = self.charge_job("2026-05-01 08:00:00")
        self.assertEqual(invoice.state, "posted")
        tx = self._transactions(invoice)
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.operation, "offline")
        self.assertEqual(tx.amount, 3540.0)
        self.assertEqual(tx.currency_id, self.dop)
        self.assertEqual(tx.token_id, self.t_ok)
        self.assertEqual(tx.state, "done")
        self.assertIn(invoice, tx.invoice_ids)
        self.assertTrue(tx.payment_id)
        self.assertEqual(tx.payment_id.state, "paid")
        self.assertEqual(tx.payment_id.amount, 3540.0)
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(invoice.payment_state, "paid")
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(attempt.transaction_id, tx)
        self.assertTrue(attempt.date_sent)
        # R36: a message on the contract names the invoice and the amount.
        self.assertIn(invoice.name, self.messages())
        self.assertIn("3,540.00", self.messages())
        # R28: the paid invoice is sent with its PDF.
        to_alfa = self.mails_to(mails, "compras@alfa.test")
        self.assertTrue(to_alfa)
        self.assertTrue(
            any(
                att.name.endswith(".pdf")
                for mail in to_alfa
                for att in mail.attachment_ids
            )
        )
        # A second run does nothing.
        self.charge_job("2026-05-01 09:00:00")
        self.assertEqual(self.attempts(), attempt)
        self.assertEqual(self._transactions(invoice), tx)

    def test_10b_scheduled_charge_with_outstanding_account(self):
        """Test 10 (R25, R28) in a database with bank reconciliation, issue #199:
        the provider's payment method line names the Outstanding Receipts
        account. The payment is booked on it and waits for the bank statement
        ("in process", the invoice "in payment"); the invoice's amount due is 0,
        so the attempt is paid and no later run charges it again."""
        self._book_payments_as("in_payment")
        outstanding = (
            self.env["account.chart.template"]
            .with_context(allowed_company_ids=self.company.ids)
            .ref("account_journal_payment_debit_account_id")
        )
        self.assertTrue(outstanding.reconcile)
        line = self._provider_method_line()
        line.payment_account_id = outstanding
        invoice = self._may_invoice()
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "queued")

        self.charge_job("2026-05-01 08:00:00")
        self.assertEqual(invoice.state, "posted")
        tx = self._transactions(invoice)
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.amount, 3540.0)
        payment = tx.payment_id
        self.assertTrue(payment)
        self.assertEqual(payment.payment_method_line_id, line)
        self.assertEqual(payment.outstanding_account_id, outstanding)
        self.assertEqual(payment.state, "in_process")
        self.assertEqual(payment.amount, 3540.0)
        self.assertEqual(payment.move_id.state, "posted")
        self.assertIn(outstanding, payment.move_id.line_ids.account_id)
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(invoice.payment_state, "in_payment")
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(attempt.transaction_id, tx)

        # Later runs of the charge job do not charge the invoice again.
        self.charge_job("2026-05-01 09:00:00")
        self.charge_job("2026-05-04 09:00:00")
        self.assertEqual(self.attempts(), attempt)
        self.assertEqual(self._transactions(invoice), tx)
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(invoice.amount_residual, 0.0)

    def test_11_declined_then_retried_then_last(self):
        """Test 11 (R29, R30, R38): retries, their emails, the last attempt and
        the end of charge failing once the invoice is paid."""
        self.t_ok.demo_simulated_state = "error"
        invoice = self._may_invoice()
        mails = self.charge_job("2026-05-01 08:00:00")
        first = self.attempts()
        self.assertEqual(first.outcome, "declined")
        self.assertEqual(first.next_retry_date, self.dt("2026-05-04 08:00:00"))
        self.assertFalse(first.is_last)
        retry_mail = self.mails_to(mails, "compras@alfa.test")
        self.assertEqual(len(retry_mail), 1)
        body = str(retry_mail.body_html)
        for expected in (invoice.name, "3,540.00", "DOP", "4242", "4 May 2026", "CA"):
            self.assertIn(expected, body)
        self.assertIn(f"/my/contracts/{self.ca.id}", body)

        self.charge_job("2026-05-03 23:00:00")
        self.assertEqual(len(self.attempts()), 1)

        mails = self.charge_job("2026-05-04 09:00:00")
        second = self.attempts()[1:]
        self.assertEqual(len(second), 1)
        self.assertEqual(second.attempt_number, 2)
        self.assertEqual(second.origin, "retry")
        self.assertEqual(second.outcome, "declined")
        self.assertEqual(second.next_retry_date, self.dt("2026-05-07 09:00:00"))
        self.assertEqual(len(self.mails_to(mails, "compras@alfa.test")), 1)

        mails = self.charge_job("2026-05-07 10:00:00")
        third = self.attempts()[2:]
        self.assertEqual(len(third), 1)
        self.assertEqual(third.attempt_number, 3)
        self.assertEqual(third.outcome, "declined")
        self.assertTrue(third.is_last)
        self.assertFalse(third.next_retry_date)
        pay_mail = self.mails_to(mails, "compras@alfa.test")
        self.assertEqual(len(pay_mail), 1)
        self.assertIn(invoice.access_url, str(pay_mail.body_html))
        self.assertIn(f"/my/contracts/{self.ca.id}", str(pay_mail.body_html))
        self.assertTrue(self.activities())
        self.assertTrue(self.ca.charge_failing)

        with self.at("2026-05-08 12:00:00"):
            self._register_payment(invoice, payment_date="2026-05-08")
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertFalse(self.ca.charge_failing)
        self.charge_job("2026-05-10 08:00:00")
        self.assertEqual(len(self.attempts()), 3)

    def _decline_to_last(self):
        self.t_ok.demo_simulated_state = "error"
        invoice = self._may_invoice()
        for moment in (
            "2026-05-01 08:00:00",
            "2026-05-04 09:00:00",
            "2026-05-07 10:00:00",
        ):
            self.charge_job(moment)
        self.assertTrue(self.ca.charge_failing)
        return invoice

    def test_12_unpaid_contract_is_stopped(self):
        """Test 12 (R35): the stop job terminates a charge-failing contract N days
        after its last declined attempt, without the termination group."""
        invoice = self._decline_to_last()
        self.company.contract_charge_stop_days = 14
        self.assertFalse(
            self.laura.has_group("contract_termination.can_terminate_contract")
        )
        stop = self.env["contract.charge.attempt"].with_user(self.laura)
        with self.at("2026-05-20 08:00:00"), self.mock_mail_gateway():
            stop._cron_charge_stop_unpaid()
        self.assertFalse(self.ca.is_terminated)
        with self.at("2026-05-21 08:00:00"), self.mock_mail_gateway():
            stop._cron_charge_stop_unpaid()
            mails = self._new_mails
        self.assertTrue(self.ca.is_terminated)
        self.assertEqual(
            self.ca.terminate_reason_id,
            self.env.ref("contract_payment_token.terminate_reason_payment_failed"),
        )
        self.assertFalse(self.ca.terminate_reason_id.terminate_comment_required)
        self.assertEqual(str(self.ca.terminate_date), "2026-05-21")
        self.assertEqual(str(self.ca.contract_line_ids.date_end), "2026-05-31")
        self.assertIn(invoice.name, self.messages())
        self.assertFalse(self.mails_to(mails, "compras@alfa.test"))

    def test_12b_stop_setting_zero_never_stops(self):
        """R35: with the stop setting at 0 the job does nothing."""
        self._decline_to_last()
        with self.at("2026-07-01 08:00:00"):
            self.env["contract.charge.attempt"]._cron_charge_stop_unpaid()
        self.assertFalse(self.ca.is_terminated)

    def test_13_pending_then_done(self):
        """Test 13 (R28 pending): a pending charge becomes paid when the provider
        reports done and the transaction is post-processed."""
        self.t_ok.demo_simulated_state = "pending"
        invoice = self._may_invoice()
        mails = self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "pending")
        self.assertFalse(attempt.next_retry_date)
        self.assertFalse(self.mails_to(mails, "compras@alfa.test"))
        with self.at("2026-05-03 10:00:00"), self.mock_mail_gateway():
            attempt.transaction_id.action_demo_set_done()
            attempt.transaction_id._post_process()
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(invoice.amount_residual, 0.0)

    def test_13b_pending_then_error(self):
        """Test 13 (R28 pending, R29): a pending charge reported as an error is
        declined, counted from the time of the report."""
        self.t_ok.demo_simulated_state = "pending"
        self._may_invoice()
        self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        with self.at("2026-05-03 10:00:00"), self.mock_mail_gateway():
            attempt.transaction_id.action_demo_set_error()
        self.assertEqual(attempt.outcome, "declined")
        self.assertEqual(attempt.next_retry_date, self.dt("2026-05-06 10:00:00"))

    def test_14_unknown_outcome_holds_then_resume(self):
        """Test 14 (R28 unknown, R32): an unknown outcome puts the contract on
        hold; invoicing goes on; resuming queues the open invoices."""
        provider_tx = type(self.env["payment.transaction"])

        def broken(tx):
            raise ConnectionError("provider unreachable")

        may = self._may_invoice()
        with (
            patch.object(provider_tx, "_send_payment_request", broken),
            mute_logger(ATTEMPT_LOGGER),
        ):
            mails = self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "unknown")
        self.assertFalse(attempt.next_retry_date)
        self.assertTrue(self.ca.charge_on_hold)
        self.assertEqual(
            self.ca.charge_hold_reason, "unknown outcome of a charge request"
        )
        self.assertTrue(self.activities())
        self.assertFalse(self.mails_to(mails, "compras@alfa.test"))

        self.invoice_job("2026-06-01 06:00:00")
        june = self.invoices() - may
        self.assertEqual(len(june), 1)
        self.charge_job("2026-06-01 08:00:00")
        june_attempt = self.attempts(invoice=june)
        self.assertEqual(june.state, "posted")
        self.assertEqual(june_attempt.outcome, "not_attempted")
        self.assertEqual(june_attempt.reason, "automatic charges on hold")
        self.assertFalse(self._transactions(june))

        with self.at("2026-06-02 09:00:00"):
            self._register_payment(may, payment_date="2026-06-02")
            self.assertEqual(may.amount_residual, 0.0)
            wizard_action = self.ca.with_user(self.laura).action_charge_resume()
            wizard = (
                self.env[wizard_action["res_model"]]
                .with_user(self.laura)
                .with_context(**wizard_action["context"])
                .create({})
            )
            self.assertTrue(wizard.message)
            wizard.action_confirm()
        self.assertFalse(self.ca.charge_on_hold)
        queued = self.attempts().filtered(lambda a: a.outcome == "queued")
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued.invoice_id, june)
        self.assertEqual(queued.origin, "resume")
        self.charge_job("2026-06-02 09:05:00")
        self.assertEqual(queued.outcome, "paid")
        self.assertEqual(june.amount_residual, 0.0)
        body = self.messages()
        self.assertIn("on hold", body)
        self.assertIn("resumed", body)
        self.assertIn("Laura Cobros", body)

    def _unknown_outcome(self):
        """Test 14's first step: the May charge raises ConnectionError, so its
        transaction stays in draft and the attempt's outcome is unknown."""
        provider_tx = type(self.env["payment.transaction"])

        def broken(tx):
            raise ConnectionError("provider unreachable")

        may = self._may_invoice()
        with (
            patch.object(provider_tx, "_send_payment_request", broken),
            mute_logger(ATTEMPT_LOGGER),
        ):
            self.charge_job("2026-05-01 08:00:00")
        unknown = self.attempts()
        self.assertEqual(unknown.outcome, "unknown")
        self.assertEqual(unknown.transaction_id.state, "draft")
        self.assertTrue(self.ca.charge_on_hold)
        return may, unknown

    def _resume(self, moment):
        """A billing user clicks Resume automatic charges and confirms (R32)."""
        with self.at(moment):
            action = self.ca.with_user(self.laura).action_charge_resume()
            wizard = (
                self.env[action["res_model"]]
                .with_user(self.laura)
                .with_context(**action["context"])
                .create({})
            )
            message = str(wizard.message)
            self.assertIn("checked at the payment provider", message)
            self.assertIn("register the payment on the invoice", message)
            wizard.action_confirm()

    def test_14b_resume_charges_unknown_invoice_again(self):
        """Test 14b (R28 unknown, R32; our design, issue #191): resuming cancels
        the draft transaction of the unknown attempt, so that the next run
        charges the still-open invoice, once."""
        may, unknown = self._unknown_outcome()
        draft_tx = unknown.transaction_id
        self._resume("2026-05-02 09:00:00")
        # R32: the resume message names the cancelled transaction.
        self.assertIn(
            f"with an unknown outcome cancelled: {draft_tx.reference}.",
            self.messages(),
        )
        self.assertFalse(self.ca.charge_on_hold)
        self.assertEqual(draft_tx.state, "cancel")
        self.assertEqual(unknown.outcome, "unknown")
        queued = self.attempts(invoice=may) - unknown
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued.outcome, "queued")
        self.assertEqual(queued.origin, "resume")
        self.assertEqual(queued.attempt_number, 2)

        self.charge_job("2026-05-02 09:05:00")
        self.assertEqual(queued.outcome, "paid")
        self.assertEqual(may.amount_residual, 0.0)
        done = self._transactions(may).filtered(lambda tx: tx.state == "done")
        self.assertEqual(len(done), 1)
        self.assertEqual(done, queued.transaction_id)
        self.assertEqual(done.provider_id.code, "demo")
        self.assertEqual(done.token_id, self.t_ok)
        self.assertEqual(done.amount, 3540.0)
        self.assertEqual(self._transactions(may), draft_tx | done)
        # A second run charges nothing more.
        self.charge_job("2026-05-02 10:00:00")
        self.assertEqual(self.attempts(invoice=may), unknown | queued)
        self.assertEqual(self._transactions(may), draft_tx | done)

    def test_14b_resume_skips_paid_unknown_invoice(self):
        """Test 14b, second case: the money of the unknown charge was taken and
        the user registered the payment before resuming, so the invoice is not
        charged again."""
        may, unknown = self._unknown_outcome()
        draft_tx = unknown.transaction_id
        with self.at("2026-05-02 08:00:00"):
            self._register_payment(may, payment_date="2026-05-02")
        self.assertEqual(may.amount_residual, 0.0)
        self._resume("2026-05-02 09:00:00")
        self.assertFalse(self.ca.charge_on_hold)
        self.assertEqual(draft_tx.state, "cancel")
        self.assertEqual(self.attempts(invoice=may), unknown)
        self.charge_job("2026-05-02 09:05:00")
        self.assertEqual(self.attempts(invoice=may), unknown)
        self.assertEqual(self._transactions(may), draft_tx)
        self.assertEqual(may.amount_residual, 0.0)

    def test_32_user_puts_contract_on_hold(self):
        """R32: a billing user puts charges on hold with a reason; no retry runs
        while on hold."""
        self.t_ok.demo_simulated_state = "error"
        self._may_invoice()
        self.charge_job("2026-05-01 08:00:00")
        action = self.ca.with_user(self.laura).action_charge_hold()
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.laura)
            .with_context(**action["context"])
            .create({"reason": "Cliente en negociación"})
        )
        wizard.action_confirm()
        self.assertTrue(self.ca.charge_on_hold)
        self.assertEqual(self.ca.charge_hold_reason, "Cliente en negociación")
        self.assertIn("Cliente en negociación", self.messages())
        self.charge_job("2026-05-05 08:00:00")
        self.assertEqual(len(self.attempts()), 1)

    def test_17_currency_not_accepted(self):
        """Test 17 (R25 step 7): the provider does not take the invoice's
        currency."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.0)])
        token = self._token(self.epsilon, "5555", "done")
        ce = self._create_contract(
            "CE", self.epsilon, token=token, price=100.0, quantity=1, currency=usd
        )
        self.provider.available_currency_ids = [Command.set(self.dop.ids)]
        self.invoice_job("2026-05-01 06:00:00")
        invoice = self.invoices(ce)
        self.assertEqual(invoice.currency_id, usd)
        mails = self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts(ce)
        self.assertEqual(attempt.outcome, "not_attempted")
        self.assertIn("USD", attempt.reason)
        self.assertFalse(attempt.next_retry_date)
        self.assertTrue(self.activities(ce))
        self.assertFalse(self.mails_to(mails, "admin@epsilon.test"))
        self.assertFalse(self._transactions(invoice))

    def test_18_manual_charge_button(self):
        """Test 18 (R24, R31): invoices made with the manual button are not
        queued; the charge button queues an attempt."""
        may = self._may_invoice()
        self.charge_job("2026-05-01 08:00:00")
        with self.at("2026-05-15 08:00:00"):
            june = self.ca.with_user(self.manager).recurring_create_invoice()
        self.assertEqual(june.state, "draft")
        self.assertFalse(self.attempts(invoice=june))
        june.with_user(self.laura).action_post()
        june_laura = june.with_user(self.laura)
        self.assertTrue(june_laura.contract_charge_available)
        self.assertFalse(may.with_user(self.laura).contract_charge_available)
        with self.at("2026-05-15 08:10:00"):
            june_laura.action_contract_charge()
        attempt = self.attempts(invoice=june)
        self.assertEqual(attempt.origin, "manual")
        self.assertEqual(attempt.attempt_number, 1)
        self.assertEqual(attempt.outcome, "queued")
        self.assertTrue(june_laura.contract_charge_queued)
        self.assertFalse(june_laura.contract_charge_available)
        self.charge_job("2026-05-15 08:15:00")
        self.assertEqual(attempt.outcome, "paid")
        june_laura.invalidate_recordset()
        self.assertFalse(june_laura.contract_charge_available)
        # While on hold, the button is not shown.
        with self.at("2026-05-16 08:00:00"):
            july = self.ca.with_user(self.manager).recurring_create_invoice()
        july.action_post()
        self.assertTrue(july.with_user(self.laura).contract_charge_available)
        self.ca._charge_put_on_hold("revisión")
        july.invalidate_recordset()
        self.assertFalse(july.with_user(self.laura).contract_charge_available)
        with self.assertRaises(UserError):
            july.with_user(self.laura).action_contract_charge()

    def test_18b_manual_charge_without_automatic_charging(self):
        """R31: the button works when Charge automatically is off; such
        contracts' scheduled invoices are not queued (R24)."""
        self.ca.charge_automatically = False
        invoice = self._may_invoice()
        self.assertFalse(self.attempts())
        invoice.action_post()
        self.assertTrue(invoice.with_user(self.laura).contract_charge_available)
        invoice.with_user(self.laura).action_contract_charge()
        self.charge_job("2026-05-01 08:00:00")
        self.assertEqual(self.attempts().outcome, "paid")

    def test_19_one_attempt_failing_does_not_undo_another(self):
        """Test 19 (R26): an error after CB's provider request leaves CB unknown
        and on hold, and CA's payment is kept."""
        t_beta = self._token(self.beta, "1111", "done")
        cb = self._create_contract("CB", self.beta, token=t_beta)
        self.invoice_job("2026-05-01 06:00:00")
        self.assertEqual(len(self.attempts(cb)), 1)
        tx_class = type(self.env["payment.transaction"])
        original = tx_class._charge_with_token
        beta = self.beta

        def charge_then_fail(tx):
            original(tx)
            if tx.partner_id == beta:
                raise RuntimeError("error after the provider request")

        with (
            patch.object(tx_class, "_charge_with_token", charge_then_fail),
            mute_logger(ATTEMPT_LOGGER),
        ):
            self.charge_job("2026-05-01 08:00:00")
        ca_attempt = self.attempts()
        cb_attempt = self.attempts(cb)
        self.assertEqual(ca_attempt.outcome, "paid")
        self.assertTrue(ca_attempt.transaction_id.payment_id)
        self.assertEqual(ca_attempt.invoice_id.amount_residual, 0.0)
        self.assertEqual(cb_attempt.outcome, "unknown")
        self.assertTrue(cb.charge_on_hold)
        self.assertTrue(cb_attempt.transaction_id)

    def test_21_pending_reminder(self):
        """Test 21 (R33): one activity when a charge is still pending 5 days
        after its request."""
        self.t_ok.demo_simulated_state = "pending"
        self._may_invoice()
        self.charge_job("2026-05-01 08:00:00")
        check = self.env["contract.charge.attempt"]
        before = len(self.activities())
        with self.at("2026-05-05 08:00:00"):
            check._cron_charge_pending_check()
        self.assertEqual(len(self.activities()), before)
        with self.at("2026-05-06 08:00:00"):
            check._cron_charge_pending_check()
        self.assertEqual(len(self.activities()), before + 1)
        with self.at("2026-05-06 20:00:00"):
            check._cron_charge_pending_check()
        self.assertEqual(len(self.activities()), before + 1)
        self.assertEqual(self.attempts().outcome, "pending")

    def test_22_zero_retries(self):
        """Test 22 (R18, R29): with 0 retries the first decline is the last one
        and the "please pay" email goes at once."""
        self.company.contract_charge_retries = 0
        self.t_ok.demo_simulated_state = "error"
        invoice = self._may_invoice()
        mails = self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertTrue(attempt.is_last)
        self.assertFalse(attempt.next_retry_date)
        mail = self.mails_to(mails, "compras@alfa.test")
        self.assertEqual(len(mail), 1)
        self.assertIn(invoice.access_url, str(mail.body_html))
        self.assertTrue(self.ca.charge_failing)

    def test_23_payment_already_in_progress(self):
        """Test 23 (R27, R25 step 4): a payment the customer started online
        stops the automatic charge. The spec's wire transfer (payment_custom) is
        replaced by a pending demo transaction, payment_demo being this module's
        only test provider."""
        invoice = self._may_invoice()
        invoice.action_post()
        online = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.env.ref(
                        "payment_demo.payment_method_demo"
                    ).id,
                    "amount": invoice.amount_residual,
                    "currency_id": invoice.currency_id.id,
                    "partner_id": self.alfa.id,
                    "operation": "online_redirect",
                    "invoice_ids": [Command.set(invoice.ids)],
                }
            )
        )
        online._set_pending()
        self.charge_job("2026-05-01 08:00:00")
        attempt = self.attempts()
        self.assertEqual(attempt.outcome, "cancelled")
        self.assertEqual(attempt.reason, "a payment is already in progress")
        self.assertEqual(self._transactions(invoice), online)
