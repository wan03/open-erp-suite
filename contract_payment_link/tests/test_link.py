# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 91 to 98 of specs/payment_btcpay_coins.md (section 15.12,
M7): contracts paid by a link sent with each invoice. The portal pages
(R123, R129) are tested in test_portal.py."""

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged

from .common import LANG, SPEC_NOW, ContractLinkCommon

BOTH = (
    "Elija cobrar con el método de pago guardado o enviar un enlace de pago, no ambos."
)


@tagged("post_install", "-at_install")
class TestContractLink(ContractLinkCommon):
    # ------------------------------------------------------------- R120

    def test_91_both_modes_refused(self):
        """R120 (test 91): charging the saved method and sending a link cannot
        both be on, on a template or on a contract."""
        with self.assertRaises(ValidationError) as caught:
            self.ct1.with_context(lang=LANG).charge_automatically = True
        self.assertEqual(caught.exception.args[0], BOTH)
        with self.assertRaises(ValidationError):
            self.k1.charge_automatically = True
        self.assertTrue(self.k1.charge_by_link)

    def test_91b_contract_takes_template_mode(self):
        """R120: a contract takes the template's mode when it is created and
        when its template changes."""
        self.assertTrue(self.k1.charge_by_link)
        self.assertFalse(self.k1.charge_automatically)
        # Created from code with a template.
        k2 = self.env["contract.contract"].create(
            {
                "name": "K2",
                "partner_id": self.p1.id,
                "contract_type": "sale",
                "contract_template_id": self.ct1.id,
            }
        )
        self.assertTrue(k2.charge_by_link)
        # Template changed in the form: the saved-method template switches
        # the mode, and back.
        with Form(self.k1, view="contract.contract_contract_customer_form_view") as f:
            f.contract_template_id = self.template
            self.assertTrue(f.charge_automatically)
            self.assertFalse(f.charge_by_link)
        self.assertTrue(self.k1.charge_automatically)
        self.assertFalse(self.k1.charge_by_link)
        with Form(self.k1, view="contract.contract_contract_customer_form_view") as f:
            f.contract_template_id = self.ct1
            self.assertTrue(f.charge_by_link)
            self.assertFalse(f.charge_automatically)
        self.assertTrue(self.k1.charge_by_link)

    def test_91c_template_form(self):
        """R120: the option is on the template form."""
        with Form(self.ct1) as f:
            f.charge_by_link = False
            f.charge_automatically = True
        self.assertFalse(self.ct1.charge_by_link)

    # ------------------------------------------------------- R121, R122

    def test_92_scheduled_invoice_link_sent(self):
        """R121, R122 (test 92): the scheduled invoicing queues the invoice;
        the charge job posts it and emails P1 the invoice PDF and the signed
        payment link; the attempt is link_sent, sent at 12:00."""
        invoice = self.k1_invoice()
        attempt = self.attempts(self.k1)
        self.assertEqual(len(attempt), 1)
        self.assertEqual(attempt.origin, "scheduled")
        self.assertEqual(attempt.charge_mode, "link")
        self.assertEqual(attempt.outcome, "queued")
        mails = self.charge_job(SPEC_NOW)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.amount_total, 1180.0)
        self.assertEqual(attempt.outcome, "link_sent")
        self.assertEqual(attempt.date_sent, self.dt(SPEC_NOW))
        self.assertFalse(attempt.transaction_id)
        self.assertFalse(attempt.token_id)
        self.assertEqual(attempt.amount, 1180.0)
        mail = self.to_p1(mails)
        self.assertEqual(len(mail), 1)
        self.assertEqual(
            mail.subject, f"Su factura {invoice.name} está lista para pagar"
        )
        self.assertTrue(mail.email_from)
        self.assertNotEqual(mail.state, "exception")
        link = invoice._get_portal_payment_link()
        self.assertEqual(attempt.payment_link, link)
        self.assertIn("amount=1180.0", link)
        self.assertIn("payment_token=", link)
        self.assertIn(link, self.text(mail))
        pdf = mail.attachment_ids.filtered(lambda a: a.name.endswith(".pdf"))
        self.assertEqual(len(pdf), 1)
        self.assertIn(invoice.name.replace("/", "_"), pdf.name)
        # No payment was requested from any provider.
        self.assertFalse(self._transactions(invoice))
        # The R36 message on the contract names the new outcome.
        label = dict(attempt._fields["outcome"]._description_selection(self.env))
        self.assertIn(label["link_sent"], self.messages(self.k1))

    def test_92b_preparation_rules(self):
        """R122: the preparation rules of saved-method charges apply: a
        cancelled invoice and an invoice with nothing due get no link."""
        invoice = self.k1_invoice()
        invoice.button_cancel()
        mails = self.charge_job(SPEC_NOW)
        attempt = self.attempts(self.k1)
        self.assertEqual(attempt.outcome, "cancelled")
        self.assertEqual(attempt.reason_code, "invoice_cancelled")
        self.assertFalse(self.to_p1(mails))
        self.invoice_job("2027-01-01 06:00:00")
        january = self.invoices(self.k1) - invoice
        january.action_post()
        self._register_payment(january)
        mails = self.charge_job("2027-01-01 12:00:00")
        attempt = self.attempts(self.k1, january)
        self.assertEqual(attempt.outcome, "cancelled")
        self.assertEqual(attempt.reason_code, "nothing_due")
        self.assertFalse(self.to_p1(mails))

    def test_92c_customer_without_email(self):
        """R122 (our design): without an email address no link can be sent;
        the attempt is not attempted and the responsible gets an activity."""
        self.p1.email = False
        self.k1_invoice()
        self.charge_job(SPEC_NOW)
        attempt = self.attempts(self.k1)
        self.assertEqual(attempt.outcome, "not_attempted")
        self.assertEqual(attempt.reason_code, "no_email")
        self.assertTrue(self.activities(self.k1))

    # ------------------------------------------------------------- R124

    def test_93_done_transaction_pays_the_attempt(self):
        """R124 (test 93): a done transaction linked to the invoice makes the
        attempt paid."""
        invoice, __ = self.k1_link_sent()
        attempt = self.attempts(self.k1)
        tx = self.tx(invoice)
        with self.at("2026-12-02 09:00:00"):
            tx._set_done()
        self.assertEqual(attempt.outcome, "paid")
        self.assertEqual(attempt.date_outcome, self.dt("2026-12-02 09:00:00"))
        self.assertEqual(attempt.transaction_id, tx)

    def test_93b_pending_transaction(self):
        """R124 (test 93, second run): a pending transaction makes the
        attempt pending; when it is done the attempt is paid; when it fails
        the link waits for the customer again."""
        invoice, __ = self.k1_link_sent()
        attempt = self.attempts(self.k1)
        tx = self.tx(invoice)
        tx._set_pending()
        self.assertEqual(attempt.outcome, "pending")
        self.assertEqual(attempt.transaction_id, tx)
        tx._set_canceled()
        self.assertEqual(attempt.outcome, "link_sent")
        self.assertEqual(attempt.date_sent, self.dt(SPEC_NOW))
        second = self.tx(invoice)
        second._set_pending()
        self.assertEqual(attempt.outcome, "pending")
        second._set_done()
        self.assertEqual(attempt.outcome, "paid")
        # A failed payment never declines a link attempt (no retries).
        self.assertFalse(attempt.next_retry_date)

    def test_93c_paid_another_way(self):
        """R124: an invoice with no residual left (paid by other means) makes
        the attempt paid at the next run of the jobs."""
        invoice, __ = self.k1_link_sent()
        attempt = self.attempts(self.k1)
        self._register_payment(invoice)
        mails = self.followup("2026-12-04 12:00:00")
        self.assertEqual(attempt.outcome, "paid")
        self.assertFalse(self.to_p1(mails))

    def test_93d_pending_reminder(self):
        """R124: the existing pending reminder (CRR R33, 5 days) applies to a
        pending link attempt."""
        invoice, __ = self.k1_link_sent()
        attempt = self.attempts(self.k1)
        with self.at("2026-12-02 12:00:00"):
            self.tx(invoice)._set_pending()
        self.followup("2026-12-07 12:00:00")
        self.assertTrue(attempt.pending_reminded)
        self.assertTrue(self.activities(self.k1))

    # ------------------------------------------------------------- R125

    def test_94_reminders(self):
        """R125 (test 94): reminders on day 3 and 7 after sending, each once,
        with the same link."""
        invoice, __ = self.k1_link_sent()
        attempt = self.attempts(self.k1)
        subject = f"Recordatorio: su factura {invoice.name} sigue pendiente de pago"
        self.assertFalse(self.to_p1(self.followup("2026-12-03 12:00:00")))
        first = self.to_p1(self.followup("2026-12-04 12:00:00"))
        self.assertEqual(len(first), 1)
        self.assertEqual(first.subject, subject)
        self.assertTrue(first.email_from)
        self.assertNotEqual(first.state, "exception")
        self.assertIn(attempt.payment_link, self.text(first))
        self.assertTrue(attempt.link_reminder_1_sent)
        self.assertFalse(self.to_p1(self.followup("2026-12-05 12:00:00")))
        second = self.to_p1(self.followup("2026-12-08 12:00:00"))
        self.assertEqual(len(second), 1)
        self.assertEqual(second.subject, subject)
        self.assertTrue(attempt.link_reminder_2_sent)
        self.assertFalse(self.to_p1(self.followup("2026-12-09 12:00:00")))
        self.assertEqual(attempt.outcome, "link_sent")

    def test_94b_no_reminder_while_pending(self):
        """R125 (test 94): with a pending transaction on 2026-12-04, no
        reminder."""
        invoice, __ = self.k1_link_sent()
        tx = self.tx(invoice)
        tx._set_pending()
        self.assertFalse(self.to_p1(self.followup("2026-12-04 12:00:00")))
        # Once that payment fails, the reminder goes out.
        tx._set_canceled()
        reminder = self.to_p1(self.followup("2026-12-05 12:00:00"))
        self.assertEqual(len(reminder), 1)
        self.assertTrue(reminder.subject.startswith("Recordatorio"))

    def test_94c_reminder_days_setting(self):
        """R125: the company chooses the reminder days."""
        self.company.write(
            {"contract_link_reminder_days_1": 2, "contract_link_reminder_days_2": 5}
        )
        self.k1_link_sent()
        self.assertTrue(self.to_p1(self.followup("2026-12-03 12:00:00")))
        self.assertTrue(self.to_p1(self.followup("2026-12-06 12:00:00")))
        with self.assertRaises(ValidationError):
            self.company.contract_link_reminder_days_2 = 1

    # ------------------------------------------------------------- R126

    def test_95_unpaid_then_stopped(self):
        """R126 (test 95): still unpaid 15 days after sending, the attempt is
        unpaid and K1 failing; with stop days 10, the follow-up job of
        2026-12-26 terminates K1 with contract_payment_token's reason."""
        self.company.contract_charge_stop_days = 10
        self.k1_link_sent()
        attempt = self.attempts(self.k1)
        self.followup("2026-12-15 12:00:00")
        self.assertEqual(attempt.outcome, "link_sent")
        self.assertFalse(self.k1.charge_failing)
        self.followup("2026-12-16 12:00:00")
        self.assertEqual(attempt.outcome, "unpaid")
        self.assertTrue(self.k1.charge_failing)
        self.assertEqual(
            dict(
                attempt.with_context(lang=LANG)
                ._fields["outcome"]
                ._description_selection(attempt.with_context(lang=LANG).env)
            )["unpaid"],
            "Sin pagar",
        )
        self.followup("2026-12-25 12:00:00")
        self.assertFalse(self.k1.is_terminated)
        self.followup("2026-12-26 12:00:00")
        self.assertTrue(self.k1.is_terminated)
        self.assertEqual(
            self.k1.terminate_reason_id,
            self.env.ref("contract_payment_token.terminate_reason_payment_failed"),
        )

    def test_95b_paid_after_unpaid(self):
        """R126: once the invoice is paid the contract is no longer failing."""
        invoice, __ = self.k1_link_sent()
        self.followup("2026-12-16 12:00:00")
        self.assertTrue(self.k1.charge_failing)
        self._register_payment(invoice)
        self.assertFalse(self.k1.charge_failing)

    # ------------------------------------------------------------- R127

    def test_96_on_hold(self):
        """R127 (test 96): a contract on hold gets no link and no reminder."""
        self.k1_invoice()
        self.k1._charge_put_on_hold("Prueba")
        mails = self.charge_job(SPEC_NOW)
        attempt = self.attempts(self.k1)
        self.assertFalse(self.to_p1(mails))
        self.assertEqual(attempt.outcome, "not_attempted")
        self.assertEqual(attempt.reason_code, "on_hold")

    def test_96b_no_reminder_on_hold_then_resume(self):
        """R127: a link sent before the hold gets no reminder during it; on
        resume the invoice whose link is waiting is not sent again, and an
        invoice that waited for the hold gets its link."""
        invoice, __ = self.k1_link_sent()
        self.k1._charge_put_on_hold("Prueba")
        self.assertFalse(self.to_p1(self.followup("2026-12-04 12:00:00")))
        self.invoice_job("2027-01-01 06:00:00")
        january = self.invoices(self.k1) - invoice
        self.assertFalse(self.to_p1(self.charge_job("2027-01-01 12:00:00")))
        self.assertEqual(self.attempts(self.k1, january).reason_code, "on_hold")
        self.k1._charge_resume()
        resumed = self.attempts(self.k1).filtered(lambda a: a.origin == "resume")
        self.assertEqual(resumed.invoice_id, january)
        self.assertEqual(resumed.charge_mode, "link")
        mails = self.to_p1(self.charge_job("2027-01-01 13:00:00"))
        self.assertEqual(len(mails), 1)
        self.assertIn(january.name, mails.subject)

    # ------------------------------------------------------------- R128

    def test_97_send_link_by_hand(self):
        """R128 (test 97): «Enviar enlace de pago» queues a manual attempt for
        the posted invoices with a residual; the new link replaces the one
        sent before."""
        invoice, __ = self.k1_link_sent()
        first = self.attempts(self.k1)
        self.k1.with_user(self.laura).action_charge_send_link()
        manual = self.attempts(self.k1) - first
        self.assertEqual(len(manual), 1)
        self.assertEqual(manual.origin, "manual")
        self.assertEqual(manual.charge_mode, "link")
        self.assertEqual(manual.invoice_id, invoice)
        self.assertEqual(manual.attempt_number, 2)
        mails = self.to_p1(self.charge_job("2026-12-02 12:00:00"))
        self.assertEqual(len(mails), 1)
        self.assertEqual(manual.outcome, "link_sent")
        self.assertEqual(first.outcome, "cancelled")
        self.assertEqual(first.reason_code, "link_resent")
        # Only the newer link is followed: one reminder on 2026-12-05.
        self.assertFalse(self.to_p1(self.followup("2026-12-04 12:00:00")))
        self.assertEqual(len(self.to_p1(self.followup("2026-12-05 12:00:00"))), 1)

    def test_97b_send_link_rules(self):
        """R128: nothing to send is refused; only billing users send links."""
        with self.assertRaises(UserError):
            self.k1.with_user(self.laura).action_charge_send_link()
        self.k1_invoice()
        outsider = self.env["res.users"].create(
            {"name": "Sin facturación", "login": "sin.facturacion"}
        )
        with self.assertRaises(AccessError):
            self.k1.with_user(outsider).sudo(False).action_charge_send_link()

    # ------------------------------------------------------- R130, R131

    def test_98_switching_modes(self):
        """R130, R131 (test 98): a queued link attempt keeps its mode after K1
        switches to the saved method; the next scheduled invoice is charged to
        the token; switching back keeps the token on K1."""
        token = self._dummy_token(self.p1)
        self.k1.payment_token_id = token
        invoice = self.k1_invoice()
        # R131: in link mode the saved method is not used.
        self.charge_job(SPEC_NOW)
        self.assertEqual(self.attempts(self.k1).outcome, "link_sent")
        self.assertFalse(self._transactions(invoice))
        with self.at("2026-12-10 09:00:00"):
            self.k1.with_user(self.laura).action_charge_send_link()
            queued = self.attempts(self.k1)[-1]
            self.k1.write({"charge_by_link": False, "charge_automatically": True})
        self.assertEqual(queued.charge_mode, "link")
        mails = self.charge_job("2026-12-10 12:00:00")
        self.assertEqual(queued.outcome, "link_sent")
        self.assertEqual(len(self.to_p1(mails)), 1)
        self.assertFalse(self._transactions(invoice))
        # The next scheduled invoice is charged to the token.
        self.invoice_job("2027-01-01 06:00:00")
        january = self.invoices(self.k1) - invoice
        with self._provider_answers("done"):
            mails = self.charge_job("2027-01-01 12:00:00")
        charge = self.attempts(self.k1, january)
        self.assertEqual(charge.charge_mode, "token")
        self.assertEqual(charge.token_id, token)
        self.assertEqual(charge.outcome, "paid")
        self.assertEqual(charge.transaction_id.token_id, token)
        self.assertFalse(
            self.to_p1(mails).filtered(lambda m: "lista para pagar" in m.subject)
        )
        # Back to link mode: the token stays on the contract.
        self.k1.write({"charge_automatically": False, "charge_by_link": True})
        self.assertEqual(self.k1.payment_token_id, token)

    # ------------------------------------------------------------- R125, R126

    def test_99_settings(self):
        """R125, R126: defaults 3, 7 and 15, in the invoicing settings."""
        self.assertEqual(self.env.company.contract_link_reminder_days_1, 3)
        self.assertEqual(self.env.company.contract_link_reminder_days_2, 7)
        self.assertEqual(self.env.company.contract_link_unpaid_days, 15)
        self.env["res.config.settings"].create(
            {"contract_link_unpaid_days": 20}
        ).execute()
        self.assertEqual(self.env.company.contract_link_unpaid_days, 20)
