# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section K of specs/payment_charge_request.md, reminders by WhatsApp (R99a):
acceptance test 67 on the schedule of test 50, each refusal of the WhatsApp
module (consent, approved template, a number, Meta's answer), the email
fallback, and "never twice"."""

from odoo.tests import tagged

from odoo.addons.payment_charge_request.tests.common import text

from .common import JUAN_DIGITS, ChargeWhatsAppCommon

REMINDER = "recordatorio de pago"
DUE = "2027-01-07 14:00:00"  # three days after the share (test 50)


@tagged("post_install", "-at_install")
class TestWhatsAppReminders(ChargeWhatsAppCommon):
    def _shared_charge(self, partner=None, **values):
        values.setdefault("expiry_date", "2027-01-10 22:00:00")
        charge = self.create_charge(partner=partner, **values)
        charge.with_user(self.rosa).action_link_copied()
        return charge

    def _run(self, moment, email=None):
        """Run the job of R73 at `moment` (UTC); return the reminder emails to
        `email` (Juan by default)."""
        email = email or "juan@cliente.test"
        self.move_to(moment)
        with self.mock_mail_gateway():
            self.env["payment.charge.request"]._cron_expire_and_remind()
        self.env.invalidate_all()
        return self._new_mails.filtered(
            lambda m: REMINDER in (m.subject or "")
            and email in m.recipient_ids.mapped("email")
        )

    def _template_sends(self):
        return [
            body for body in self.meta.bodies() if body.get("type") == "template"
        ]

    def _notes(self, charge):
        return [body for body in self.bodies(charge) if "WhatsApp" in body]

    # ------------------------------------------------------------------ test 67

    def test_67_whatsapp_channel(self):
        """R99a (test 67): channel "WhatsApp" and an approved template: the
        reminder of test 50 goes to Meta with the template and no email is
        sent; it counts as one reminder."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        charge = self._shared_charge()
        self.assertFalse(self._run("2027-01-07 13:00:00"))
        self.assertFalse(self.meta.message_calls())
        self.assertFalse(self._run(DUE))
        sends = self._template_sends()
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["to"], f"+{JUAN_DIGITS}")
        self.assertEqual(sends[0]["template"]["name"], "charge_reminder")
        self.assertEqual(sends[0]["template"]["language"]["code"], "es")
        parameters = [
            text(p["text"]) for p in sends[0]["template"]["components"][0]["parameters"]
        ]
        self.assertEqual(
            parameters,
            [
                "Juan Pérez",
                "Juego de sillas (anticipo)",
                "RD$ 5,900.00",
                charge.public_url,
            ],
        )
        self.assertEqual(charge.reminder_count, 1)
        self.assertEqual(charge.last_reminder_date, self.utc(DUE))
        # R72: posted on the charge.
        message = self.whatsapp_messages(charge)
        self.assertEqual(len(message), 1)
        self.assertEqual(
            self.gateway_notification(message).notification_status, "sent"
        )
        # The share note of R99 is for sharing, not for reminders.
        self.assertFalse(
            [b for b in self.bodies(self.juan) if "enviado por WhatsApp" in b]
        )
        # Item 5 and the before-expiry reminder (test 50).
        self.assertFalse(self._run("2027-01-07 19:00:00"))
        self.assertEqual(len(self._template_sends()), 1)
        self.assertFalse(self._run("2027-01-09 22:00:00"))
        self.assertEqual(len(self._template_sends()), 2)
        self.assertEqual(charge.reminder_count, 2)

    def test_67_opt_out_goes_by_email(self):
        """R99a (test 67): when Juan has opted out, WhatsApp refuses and the
        reminder goes by email, once; no request reaches Meta."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        self.consent_juan.state = "opt_out"
        charge = self._shared_charge()
        with self.assertNoCall():
            mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertIn(charge.public_url, mails.body_html)
        self.assertEqual(charge.reminder_count, 1)
        self.assertFalse(self.whatsapp_messages(charge))
        # The salesperson can see why WhatsApp was not used.
        self.assertTrue(self._notes(charge))

    # ------------------------------------------------------------------ refusals

    def _assert_email_instead(self, charge):
        with self.assertNoCall():
            mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertEqual(charge.reminder_count, 1)
        self.assertFalse(self.whatsapp_messages(charge))

    def test_99a_no_consent_goes_by_email(self):
        """R99a (WA R32): no consent recorded, so no template; email instead."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        self.consent_juan.unlink()
        self._assert_email_instead(self._shared_charge())

    def test_99a_template_not_approved_goes_by_email(self):
        """R99a (WA R12): the template must be approved (here paused by
        Meta); email instead."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        self.reminder_template.state = "paused"
        self._assert_email_instead(self._shared_charge())

    def test_99a_no_template_goes_by_email(self):
        """R99a: channel "WhatsApp" without a template: email instead."""
        self.set_reminder_channel("whatsapp")
        self._assert_email_instead(self._shared_charge())

    def test_99a_no_number_goes_by_email(self):
        """R99a (WA R11): a customer without a number: email instead."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        self.juan.phone = False
        self._assert_email_instead(self._shared_charge())

    def test_99a_meta_refusal_never_twice(self):
        """R99a: Meta refuses the template (a temporary error that WhatsApp
        would retry): the reminder goes by email, and WhatsApp does not send
        it later as well."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        charge = self._shared_charge()
        self.meta.queue_error(131000, "Something went wrong")
        mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertEqual(len(self.meta.message_calls()), 1)
        message = self.whatsapp_messages(charge)
        notification = self.gateway_notification(message)
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(charge.reminder_count, 1)
        # WhatsApp's retry job finds nothing to send again.
        self.move_to("2027-01-07 18:00:00")
        self.env["mail.notification"]._cron_whatsapp_retry()
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(charge.reminder_count, 1)

    def test_99a_refused_without_email(self):
        """R99a, R72: a customer with neither email nor WhatsApp gets nothing,
        and nothing fails."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        charge = self._shared_charge(partner=self.lucia, amount=100.0)
        with self.assertNoCall():
            self._run(DUE, email="nobody@example.test")
        self.assertEqual(charge.reminder_count, 0)
        self.assertEqual(charge.reminders_used, "3")

    def test_99a_whatsapp_without_email(self):
        """R99a: with channel "WhatsApp", a customer with no email but a
        WhatsApp number and consent gets the reminder (R72 item 4 is the
        email's condition only)."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        self.juan.email = False
        charge = self._shared_charge()
        self._run(DUE)
        self.assertEqual(len(self._template_sends()), 1)
        self.assertEqual(charge.reminder_count, 1)

    # ------------------------------------------------------------------ channels

    def test_99a_email_is_the_default(self):
        """R99a: the default channel is email; WhatsApp is not used."""
        self.assertEqual(self.company.charge_reminder_channel, "email")
        self.assertFalse(self.company.charge_reminder_whatsapp_template_id)
        self.set_settings(charge_reminder_whatsapp_template_id=self.reminder_template.id)
        charge = self._shared_charge()
        with self.assertNoCall():
            mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertEqual(charge.reminder_count, 1)

    def test_99a_both(self):
        """R99a: channel "both" sends the email and the WhatsApp template; it
        counts as one reminder."""
        self.set_reminder_channel("both", self.reminder_template)
        charge = self._shared_charge()
        mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertEqual(len(self._template_sends()), 1)
        self.assertEqual(charge.reminder_count, 1)

    def test_99a_both_opted_out(self):
        """R99a: channel "both" and an opted-out customer: the email only."""
        self.set_reminder_channel("both", self.reminder_template)
        self.consent_juan.state = "opt_out"
        charge = self._shared_charge()
        with self.assertNoCall():
            mails = self._run(DUE)
        self.assertEqual(len(mails), 1)
        self.assertEqual(charge.reminder_count, 1)

    def test_99a_one_message_for_several_due(self):
        """R72, R99a: several due reminders give one WhatsApp message."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        charge = self._shared_charge()
        self._run("2027-01-09 22:00:00")
        self.assertEqual(len(self._template_sends()), 1)
        self.assertEqual(charge.reminder_count, 1)
        self.assertEqual(sorted(charge.reminders_used.split(",")), ["3", "before"])

    def test_99a_conditions_still_apply(self):
        """R99a: items 1-3 and 5 of R72 hold for WhatsApp too: "No reminders"
        and a payment in progress stop it."""
        self.set_reminder_channel("whatsapp", self.reminder_template)
        quiet = self._shared_charge(no_reminders=True)
        busy = self._shared_charge(amount=300.0)
        self.move_to("2027-01-07 12:00:00")
        self.pay(busy, self.p_transfer, state="pending")
        with self.assertNoCall():
            self._run(DUE)
        self.assertEqual(quiet.reminder_count, 0)
        self.assertEqual(busy.reminder_count, 0)
