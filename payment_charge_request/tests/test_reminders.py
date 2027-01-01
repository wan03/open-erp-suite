# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section G of specs/payment_charge_request.md: acceptance tests 50-52 and 93
(manual reminder)."""

from odoo.tests import tagged

from .common import ChargeCommon, text

REMINDER = "recordatorio de pago"
CUSTOMER_EMAIL = "juan@cliente.test"


@tagged("post_install", "-at_install")
class TestReminders(ChargeCommon):
    def _shared_charge(self, partner=None, **values):
        values.setdefault("expiry_date", "2027-01-10 22:00:00")
        charge = self.create_charge(partner=partner, **values)
        charge.with_user(self.rosa).action_link_copied()
        return charge

    def _run(self, moment):
        self.move_to(moment)
        with self.mock_mail_gateway():
            self.env["payment.charge.request"]._cron_expire_and_remind()
        # Reminders that reach the customer (followers get their usual copy).
        return self._new_mails.filtered(
            lambda m: REMINDER in (m.subject or "")
            and CUSTOMER_EMAIL in m.recipient_ids.mapped("email")
        )

    def test_50_schedule(self):
        """R72, R73 (test 50): three days after sharing, and one day before
        the expiry."""
        charge = self._shared_charge()
        self.assertFalse(self._run("2027-01-07 13:00:00"))
        mails = self._run("2027-01-07 14:00:00")
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails.recipient_ids.email, CUSTOMER_EMAIL)
        self.assertIn(charge.public_url, mails.body_html)
        self.assertEqual(charge.reminder_count, 1)
        self.assertEqual(charge.last_reminder_date, self.utc("2027-01-07 14:00:00"))
        self.assertFalse(self._run("2027-01-07 19:00:00"))
        mails = self._run("2027-01-09 22:00:00")
        self.assertEqual(len(mails), 1)
        self.assertEqual(charge.reminder_count, 2)
        self.assertFalse(self._run("2027-01-10 16:00:00"))
        template = self.env.ref("payment_charge_request.mail_template_charge_reminder")
        self.assertEqual(
            template.with_context(lang="es_DO").name, "Cobro: recordatorio"
        )

    def test_51_conditions(self):
        """R72 (test 51): a pending payment delays the reminder; "No
        reminders" and a customer without email stop it."""
        charge = self._shared_charge()
        self.move_to("2027-01-07 12:00:00")
        tx = self.pay(charge, self.p_transfer, state="pending")
        self.assertFalse(self._run("2027-01-07 14:00:00"))
        self.move_to("2027-01-07 15:00:00")
        self.set_tx_state(tx, "cancel")
        self.assertFalse(charge.is_in_progress)
        self.assertEqual(len(self._run("2027-01-07 16:00:00")), 1)
        # "No reminders".
        quiet = self._shared_charge(no_reminders=True)
        self._run("2027-01-07 17:00:00")
        self._run("2027-01-09 23:00:00")
        self.assertEqual(quiet.reminder_count, 0)
        # Lucía has no email.
        lucia = self._shared_charge(partner=self.lucia, amount=100.0)
        self._run("2027-01-10 00:00:00")
        self.assertEqual(lucia.reminder_count, 0)
        # The setting off: no reminder.
        self.set_settings(charge_reminder_auto=False)
        other = self._shared_charge(amount=200.0)
        self._run("2027-01-10 01:00:00")
        self.assertEqual(other.reminder_count, 0)

    def test_52_paid_notifications(self):
        """R71, R74, R76 (test 52): messages, receipt and follow-up task."""
        charge = self.create_charge()
        with self.mock_mail_gateway():
            self.pay(charge)
        message = charge.message_ids.filtered(
            lambda m: "Cobro pagado: RD$" in text(m.body)
        )
        self.assertEqual(len(message), 1)
        self.assertIn("Cobro pagado: RD$ 5,900.00 con ", text(message.body))
        self.assertEqual(
            message.subtype_id, self.env.ref("payment_charge_request.mt_charge_paid")
        )
        self.assertIn(self.rosa.partner_id, message.notification_ids.res_partner_id)
        notes = [
            b for b in self.bodies(self.juan) if "COB/2027/00001 — Cobro pagado:" in b
        ]
        self.assertEqual(len(notes), 1)
        receipts = self.mails_to("juan@cliente.test").filtered(
            lambda m: "pago recibido" in (m.subject or "")
        )
        self.assertEqual(len(receipts), 1)
        self.assertIn("RD$ 5,900.00", text(receipts.body_html))
        self.assertIn("COB/2027/00001", receipts.body_html)
        self.assertIn(
            "Cobro COB/2027/00001 pagado: dar seguimiento.",
            self.activity_summaries(charge, self.rosa),
        )
        activity = self.activities(charge, self.rosa).filtered(
            lambda a: "dar seguimiento" in a.summary
        )
        self.assertEqual(
            activity.activity_type_id, self.env.ref("mail.mail_activity_data_todo")
        )
        self.assertEqual(str(activity.date_deadline), "2027-01-04")
        # With the receipt off, no receipt.
        self.set_settings(charge_customer_receipt=False)
        other = self.create_charge(amount=100.0)
        with self.mock_mail_gateway():
            self.pay(other)
        receipts = self.mails_to("juan@cliente.test").filtered(
            lambda m: "pago recibido" in (m.subject or "")
        )
        self.assertFalse(receipts)

    def test_76_activity_from_public_payment(self):
        """R76: the activity of a charge paid by a signed-out customer (the
        payment is processed as Community's public user) can be read by the
        salesperson, who is not in the public user's company."""
        self.set_policy("manual")
        charge = self.create_charge()
        tx = self.start_payment(charge, self.p_tarjeta)
        public = self.env.ref("base.public_user").sudo()
        self.assertNotIn(public.company_id, self.rosa.company_ids)
        tx.sudo()._set_done()
        tx.with_user(public).sudo()._post_process()
        activity = self.activities(charge, self.rosa).filtered(
            lambda a: "dar seguimiento" in a.summary
        )
        self.assertEqual(len(activity), 1)
        self.assertFalse(activity.create_uid.share)
        # What the chatter reads: the activity and the user who made it.
        activity.with_user(self.rosa).create_uid.check_access("read")
        activity.with_user(self.rosa).create_uid.read(["name"])

    def test_52b_other_messages(self):
        """R71: in progress, received with pending, not completed."""
        charge = self.create_charge(
            amount=3000.0, allow_partial=True, min_partial_amount=1000.0
        )
        tx = self.pay(charge, self.p_transfer, amount=1000.0, state="pending")
        bodies = [text(b) for b in self.bodies(charge)]
        self.assertTrue(
            any("Pago de RD$ 1,000.00 en proceso con " in b for b in bodies)
        )
        self.set_tx_state(tx, "error")
        bodies = [text(b) for b in self.bodies(charge)]
        self.assertTrue(
            any(
                "Pago no completado con " in b and "Rechazado por el banco" in b
                for b in bodies
            )
        )
        self.pay(charge, amount=1000.0)
        bodies = [text(b) for b in self.bodies(charge)]
        self.assertTrue(
            any(
                "Pago recibido: RD$ 1,000.00 con " in b
                and "Pendiente: RD$ 2,000.00." in b
                for b in bodies
            )
        )

    def test_93_manual_reminder(self):
        """R75 (test 93): "Send reminder" opens the composer; sending counts."""
        charge = self._shared_charge()
        action = charge.with_user(self.rosa).action_send_reminder()
        template = self.env.ref("payment_charge_request.mail_template_charge_reminder")
        self.assertEqual(action["context"]["default_template_id"], template.id)
        composer = (
            self.env["mail.compose.message"]
            .with_user(self.rosa)
            .with_context(**action["context"])
            .create({})
        )
        with self.mock_mail_gateway():
            composer._action_send_mail()
        self.assertEqual(charge.reminder_count, 1)
        self.assertEqual(charge.last_reminder_date, self.utc("2027-01-04 14:00:00"))
