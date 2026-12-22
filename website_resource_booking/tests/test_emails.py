# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 47-53 and 65 (email) of specs/website_resource_booking.md,
section E. The mail queue is not run unless a test says so: the tests read
the queued `mail.mail` records."""

from datetime import date, datetime
from unittest.mock import patch
from urllib.parse import urlsplit

import vobject

from odoo.tests import freeze_time, tagged

from odoo.addons.base.models.ir_mail_server import IrMail_Server, MailDeliveryException

from .common import SANTO_DOMINGO, T0, BookingCase, local

WED = date(2027, 3, 10)
THU = date(2027, 3, 11)
FRI = date(2027, 3, 12)
# Subjects of our four templates start with these words (R57, R59, R60, R63).
SUBJECTS = {
    "confirmation": "Your booking is confirmed",
    "change": "Your booking has moved",
    "cancellation": "Your booking is cancelled",
    "reminder": "Reminder of your booking",
}


@tagged("post_install", "-at_install")
class TestBookingEmails(BookingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.maria = cls._maria()

    def _ours(self, partner, kind):
        return self._mails_to(partner).filtered(
            lambda mail: mail.model == "resource.booking"
            and (mail.subject or "").startswith(SUBJECTS[kind])
        )

    def _community(self, partner):
        return self._mails_to(partner).filtered(
            lambda mail: mail.model == "calendar.event"
        )

    @staticmethod
    def _ics(mail):
        attachments = mail.attachment_ids.filtered(
            lambda att: att.mimetype.startswith("text/calendar")
        )
        return attachments, [vobject.readOne(att.raw.decode()) for att in attachments]

    @freeze_time(T0)
    def test_47_confirmation(self):
        """R56, R57, R61, R64, R65 (test 47): one queued confirmation in
        María's language with the date, times, zone, the three links and a
        REQUEST calendar file; no Community invitation for María."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.maria.lang = "es_DO"
        booking = self._website_book(local(WED, 10), lang="es_DO")
        self.assertEqual(booking.partner_id, self.maria)
        mails = self._mails_to(self.maria)
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails, self._ours(self.maria, "confirmation"))
        self.assertEqual(mails.state, "outgoing")
        body = mails.body_html
        date_format = self.env["res.lang"]._lang_get("es_DO").date_format
        self.assertIn(WED.strftime(date_format), body)
        self.assertIn("10:00", body)
        self.assertIn("10:30", body)
        self.assertIn("America/Santo_Domingo", body)
        token = booking.access_token
        base = f"http://ejemplo.test/booking/manage/{booking.id}"
        self.assertIn(f"{base}?token={token}", body)
        self.assertIn(f"{base}/reschedule?token={token}", body)
        self.assertIn(f"{base}/cancel?token={token}", body)
        attachments, calendars = self._ics(mails)
        self.assertEqual(len(attachments), 1)
        cal = calendars[0]
        self.assertEqual(cal.method.value, "REQUEST")
        self.assertIn(
            "mailto:maria@example.com",
            [att.value.lower() for att in cal.vevent.contents["attendee"]],
        )
        self.assertFalse(self._community(self.maria))
        # The message is logged in the chatter, as a message to María.
        message = mails.mail_message_id
        self.assertEqual(message.model, "resource.booking")
        self.assertEqual(message.res_id, booking.id)
        self.assertEqual(message.partner_ids, self.maria)
        # Staff get Community's notifications as without booking emails.
        attendee = booking.meeting_id.attendee_ids.filtered(
            lambda att: att.partner_id == self.ana.partner_id
        )
        with_emails = attendee._should_notify_attendee()
        self.demo.booking_emails = False
        self.assertEqual(attendee._should_notify_attendee(), with_emails)
        # R61: other attendees still get Community's invitation.
        self.assertTrue(
            self._mails_to(self.ana.partner_id).filtered(
                lambda mail: mail.model == "calendar.event"
            )
        )
        # Staff never get the booker's emails (they keep resource_booking's
        # and Community's own notifications).
        for kind in SUBJECTS:
            self.assertFalse(self._ours(self.ana.partner_id, kind), kind)

    @freeze_time(T0)
    def test_48_booking_emails_off(self):
        """R56 (test 48): without booking emails María gets Community's
        invitation and none of ours."""
        self.demo.booking_emails = False
        self._website_book(local(WED, 10))
        self.assertTrue(self._community(self.maria))
        self.assertFalse(
            self._mails_to(self.maria).filtered(
                lambda mail: mail.model == "resource.booking"
            )
        )

    @freeze_time(T0)
    def test_49_change(self):
        """R59 (test 49): Marta moves the booking in the back office: one
        "moved" email with the old and new times, SEQUENCE 1, the same UID."""
        booking = self._website_book(local(WED, 10))
        first = self._ics(self._ours(self.maria, "confirmation"))[1][0]
        booking.with_user(self.marta).write({"start": local(THU, 11)})
        self.assertEqual(booking.ics_sequence, 1)
        moved = self._ours(self.maria, "change")
        self.assertEqual(len(moved), 1)
        lang = self.env["res.lang"]._lang_get("en_US")
        self.assertIn(WED.strftime(lang.date_format), moved.body_html)
        self.assertIn("10:00", moved.body_html)
        self.assertIn(THU.strftime(lang.date_format), moved.body_html)
        self.assertIn("11:00", moved.body_html)
        cal = self._ics(moved)[1][0]
        self.assertEqual(cal.method.value, "REQUEST")
        self.assertEqual(int(cal.vevent.sequence.value), 1)
        self.assertEqual(cal.vevent.uid.value, first.vevent.uid.value)
        self.assertEqual(
            cal.vevent.dtstart.value.astimezone(SANTO_DOMINGO).replace(tzinfo=None),
            datetime(2027, 3, 11, 11),
        )
        # No Community date-change email for María.
        self.assertFalse(self._community(self.maria))

    @freeze_time(T0)
    def test_50_unschedule(self):
        """R60 (test 50): unscheduling sends one "cancelled" email with a
        CANCEL calendar file; the booking is pending."""
        booking = self._website_book(local(WED, 10))
        booking.with_user(self.marta).action_unschedule()
        self.assertEqual(booking.state, "pending")
        cancelled = self._ours(self.maria, "cancellation")
        self.assertEqual(len(cancelled), 1)
        cal = self._ics(cancelled)[1][0]
        self.assertEqual(cal.method.value, "CANCEL")
        self.assertEqual(cal.vevent.status.value, "CANCELLED")
        self.assertEqual(int(cal.vevent.sequence.value), 1)
        self.assertIn("10:00", cancelled.body_html)
        # The type is published: the email links to its page.
        self.assertIn("http://ejemplo.test/booking/product-demo", cancelled.body_html)

    def _run_cron(self, when):
        with freeze_time(when):
            self.env["resource.booking"]._cron_send_reminders()

    def test_51_reminders(self):
        """R62, R63 (test 51): one reminder when its time comes, never twice;
        moving the booking makes it due again."""
        with freeze_time(T0):
            booking = self._website_book(local(WED, 10))
        self._run_cron("2027-03-09 13:59:00")
        self.assertFalse(self._ours(self.maria, "reminder"))
        self._run_cron("2027-03-09 14:00:00")
        self.assertEqual(len(self._ours(self.maria, "reminder")), 1)
        self.assertEqual(booking.sent_reminder_ids, self.demo.reminder_ids)
        self._run_cron("2027-03-09 14:15:00")
        self.assertEqual(len(self._ours(self.maria, "reminder")), 1)
        with freeze_time("2027-03-09 14:15:00"):
            booking.with_user(self.marta).write({"start": local(FRI, 10)})
        self.assertFalse(booking.sent_reminder_ids)
        self._run_cron("2027-03-11 14:00:00")
        reminders = self._ours(self.maria, "reminder")
        self.assertEqual(len(reminders), 2)
        lang = self.env["res.lang"]._lang_get("en_US")
        self.assertIn(FRI.strftime(lang.date_format), reminders[-1].body_html)
        self.assertIn(f"token={booking.access_token}", reminders[-1].body_html)

    def test_52_reminders_skipped(self):
        """R63 (test 52): a reminder whose time had passed when the booking
        was made is skipped; cancelled bookings get none; a failure on one
        booking does not stop the others."""
        with freeze_time("2027-03-10 06:00:00"):
            late = self._website_book(local(WED, 10))
        self._run_cron("2027-03-10 06:15:00")
        self._run_cron("2027-03-10 13:00:00")
        self.assertFalse(late.sent_reminder_ids)
        self.assertFalse(self._ours(self.maria, "reminder"))
        bob = self.env["res.partner"].create(
            {"name": "Bob Test", "email": "bob@example.com"}
        )
        carla = self.env["res.partner"].create(
            {"name": "Carla Test", "email": "carla@example.com"}
        )
        with freeze_time(T0):
            cancelled = self._backend_book(local(THU, 10), self.alice)
            failing = self._backend_book(local(THU, 11), bob)
            fine = self._backend_book(local(THU, 13), carla)
            cancelled.action_cancel()
        booking_class = type(self.env["resource.booking"])
        original = booking_class._booking_send_email

        def send(records, kind, **kwargs):
            if kind == "reminder" and records == failing:
                raise ValueError("rendering failed")
            return original(records, kind, **kwargs)

        with (
            patch.object(booking_class, "_booking_send_email", send),
            self.assertLogs(
                "odoo.addons.website_resource_booking.models.resource_booking",
                "ERROR",
            ) as logs,
        ):
            self._run_cron("2027-03-10 18:00:00")
        self.assertIn(str(failing.id), "\n".join(logs.output))
        self.assertFalse(self._ours(self.alice, "reminder"))
        self.assertFalse(self._ours(bob, "reminder"))
        self.assertFalse(failing.sent_reminder_ids)
        self.assertEqual(len(self._ours(carla, "reminder")), 1)
        self.assertTrue(fine.sent_reminder_ids)

    @freeze_time(T0)
    def test_53_smtp_failure(self):
        """R65 (test 53): an SMTP failure leaves the email in exception and
        the booking confirmed."""
        booking = self._website_book(local(WED, 10))
        mail = self._ours(self.maria, "confirmation")

        def fail(*args, **kwargs):
            raise MailDeliveryException("SMTP server refused the message")

        with patch.object(IrMail_Server, "_connect__", fail):
            mail.send(raise_exception=False)
        self.assertEqual(mail.state, "exception")
        self.assertEqual(booking.state, "confirmed")
        self.assertTrue(booking.active)

    @freeze_time(T0)
    def test_65_email_escapes(self):
        """R84 (test 65): names and answers are escaped in the email."""
        self._website_book(
            local(WED, 10),
            name="<script>alert(1)</script>",
            email="xss@example.com",
            answers={
                self.q1.id: "Ejemplo Muebles SRL",
                self.q2.id: [self.opt_11_50.id],
                self.q3.id: "<img src=x onerror=alert(1)>",
            },
        )
        partner = self.env["res.partner"].search([("email", "=", "xss@example.com")])
        mail = self._ours(partner, "confirmation")
        self.assertEqual(len(mail), 1)
        self.assertIn("&lt;script&gt;", mail.body_html)
        self.assertIn("&lt;img", mail.body_html)
        self.assertNotIn("<script", mail.body_html)
        self.assertNotIn("<img src=x", mail.body_html)

    @freeze_time(T0)
    def test_57_backend_booking(self):
        """R56, R57: a booking made in the back office also sends our
        confirmation, with SEQUENCE 0."""
        booking = self._backend_book(local(WED, 10), self.maria, user=self.ana)
        mail = self._ours(self.maria, "confirmation")
        self.assertEqual(len(mail), 1)
        cal = self._ics(mail)[1][0]
        self.assertEqual(int(cal.vevent.sequence.value), 0)
        self.assertEqual(
            cal.vevent.uid.value,
            f"resource-booking-{booking.id}-"
            f"{self.env['ir.config_parameter'].sudo().get_param('database.uuid')}"
            f"@{urlsplit(booking.get_base_url()).hostname}",
        )

    @freeze_time(T0)
    def test_58_without_vobject(self):
        """R58: without `vobject` the email goes without calendar file and a
        warning is logged."""
        with (
            patch(
                "odoo.addons.website_resource_booking.models.resource_booking.vobject",
                None,
            ),
            self.assertLogs(
                "odoo.addons.website_resource_booking.models.resource_booking",
                "WARNING",
            ),
        ):
            self._website_book(local(WED, 10))
        mail = self._ours(self.maria, "confirmation")
        self.assertEqual(len(mail), 1)
        self.assertFalse(self._ics(mail)[0])
