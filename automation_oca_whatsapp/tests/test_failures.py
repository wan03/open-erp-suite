# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 40 and 41, and the blocked sends of R84, the failed
status of R90 and the reply rules of R91."""

from odoo.tests import tagged

from .common import DAY, HOUR, MINUTE, NOON, AutomationWhatsAppCase, timestamp


@tagged("post_install", "-at_install")
class TestFailures(AutomationWhatsAppCase):
    def _w1_p1(self, **kwargs):
        self.w1, self.ws1, self.ws2, self.ws3, self.ws4 = self.create_w1(
            self.p1, **kwargs
        )
        return self.w1

    def _assert_failed_children(self, record):
        """R92: a failure activates the "failed" child at once and rejects
        the "read" child."""
        ws4_step = self.record_step(self.ws4, record)
        self.assertEqual(ws4_step.state, "scheduled")
        self.assertTrue(ws4_step.scheduled_date)
        self.assertEqual(self.record_step(self.ws2, record).state, "rejected")

    def test_40_permanent_error(self):
        """Test 40 (R88 failure): Meta refuses with 131026: both
        notifications fail, the trace bounces and the "failed" child runs."""
        w1 = self._w1_p1()
        self.meta.queue_error(131026, "Message undeliverable", "not a WhatsApp user")
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.run_send_job()
        self.assertEqual(len(self.meta.message_calls()), 1)
        message = self.whatsapp_messages(self.p1)
        document, conversation = self.notification_pair(message)
        for notification in document | conversation:
            self.assertEqual(notification.notification_status, "exception")
            self.assertTrue(notification.failure_reason.startswith("[131026]"))
            self.assertFalse(notification.whatsapp_queued_date)
        trace = self.traces(self.ws1, self.p1)
        self.assertEqual(trace.trace_status, "bounce")
        self.assertEqual(trace.failure_type, "unknown")
        self.assertTrue(trace.failure_reason.startswith("[131026]"))
        self.assertFalse(trace.sent_datetime)
        self._assert_failed_children(self.p1)
        with self.at(NOON):
            self.run_step_job()
        self.assertEqual(self.text(self.p1.comment), "failed")

    def test_40_other_permanent_error_is_error(self):
        """R88: a permanent refusal other than 131026 makes the trace
        ``error``."""
        w1 = self._w1_p1()
        self.meta.queue_error(131009, "Parameter value is not valid")
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.run_send_job()
        trace = self.traces(self.ws1, self.p1)
        self.assertEqual(trace.trace_status, "error")
        self.assertEqual(trace.failure_type, "unknown")
        self._assert_failed_children(self.p1)

    def test_40_temporary_error_retried(self):
        """Test 40 (R88): a temporary error (131056) keeps the trace
        ``outgoing`` while WA's retry is planned; the retry's success makes
        it ``pending`` with the new wamid."""
        w1 = self._w1_p1()
        self.meta.queue_error(131056, "Pair rate limit hit")
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.run_send_job()
        trace = self.traces(self.ws1, self.p1)
        message = self.whatsapp_messages(self.p1)
        _document, conversation = self.notification_pair(message)
        self.assertEqual(conversation.notification_status, "exception")
        self.assertEqual(conversation.whatsapp_next_retry_date, NOON + MINUTE)
        self.assertEqual(trace.trace_status, "outgoing")
        self.assertFalse(self.record_step(self.ws4, self.p1).scheduled_date)
        self.meta.queue_success()
        with self.at(NOON + MINUTE):
            self.env["mail.notification"]._cron_whatsapp_retry()
            self.env.invalidate_all()
        self.assertEqual(len(self.meta.message_calls()), 2)
        self.assertEqual(conversation.notification_status, "sent")
        self.assertEqual(trace.trace_status, "pending")
        self.assertEqual(trace.message_id, conversation.gateway_message_id)
        self.assertEqual(trace.message_id, "wamid.OUT1")
        self.assertEqual(trace.sent_datetime, NOON + MINUTE)
        self.assertFalse(self.record_step(self.ws4, self.p1).scheduled_date)

    def test_41_consent_checked_at_send_time(self):
        """Test 41 (R88 consent at send time): an opt-out recorded after the
        step and before the send job blocks the message without a call."""
        w1 = self._w1_p1()
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.env["mail.whatsapp.consent"]._whatsapp_record(
                self.c1,
                "+18095550101",
                False,
                {"state": "opt_out", "source": "phone_call"},
            )
            self.run_send_job()
        self.assertEqual(self.meta.calls, [])
        reason = "This person opted out of WhatsApp messages from Demo Company."
        message = self.whatsapp_messages(self.p1)
        document, conversation = self.notification_pair(message)
        for notification in document | conversation:
            self.assertEqual(notification.notification_status, "exception")
            self.assertEqual(notification.failure_reason, reason)
            self.assertFalse(notification.whatsapp_error_code)
            self.assertFalse(notification.whatsapp_queued_date)
        trace = self.traces(self.ws1, self.p1)
        self.assertEqual(trace.trace_status, "cancel")
        self.assertEqual(trace.failure_type, "whatsapp_opt_out")
        self.assertEqual(trace.failure_reason, reason)
        self._assert_failed_children(self.p1)

    # ------------------------------------------------------------
    # R84: sends blocked in the step
    # ------------------------------------------------------------

    def _blocked(self, partner, failure_type, template=None):
        self.w1, self.ws1, self.ws2, self.ws3, self.ws4 = self.create_w1(
            partner, template=template
        )
        with self.at(NOON):
            self.enrol(self.w1)
            self.run_step_job()
        self.assertEqual(self.meta.calls, [])
        self.assertFalse(self.whatsapp_messages(partner))
        trace = self.traces(self.ws1, partner)
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace.trace_status, "cancel")
        self.assertEqual(trace.failure_type, failure_type)
        self.assertTrue(trace.failure_reason)
        self.assertEqual(self.record_step(self.ws1, partner).state, "done")
        self._assert_failed_children(partner)
        self.assertFalse(self.send_job_triggers())
        return trace

    def test_r84_number_missing(self):
        """R84: a contact without any number."""
        partner = self.env["res.partner"].create({"name": "Sin Número"})
        self._blocked(partner, "whatsapp_number_missing")

    def test_r84_number_format(self):
        """R84: a number that cannot be normalised."""
        partner = self.env["res.partner"].create(
            {"name": "Número Malo", "phone": "12", "country_id": self.c1.country_id.id}
        )
        self._blocked(partner, "whatsapp_number_format")

    def test_r84_opt_out(self):
        """R84: an opt-out blocks every template."""
        self.k1.state = "opt_out"
        trace = self._blocked(self.p1, "whatsapp_opt_out")
        self.assertEqual(
            trace.failure_reason,
            "This person opted out of WhatsApp messages from Demo Company.",
        )

    def test_r84_marketing_stopped(self):
        """R84: marketing stopped in WhatsApp blocks marketing templates."""
        self.k1.marketing_stopped = True
        trace = self._blocked(self.p1, "whatsapp_marketing_stopped", template=self.t2)
        self.assertEqual(
            trace.failure_reason,
            "This person stopped marketing messages in WhatsApp.",
        )

    def test_r84_bsuid_only(self):
        """R84 (WA R9): an authentication template to a user known only by
        their BSUID."""
        partner = self.env["res.partner"].create({"name": "Solo Usuario"})
        self.env["res.partner.gateway.channel"].create(
            {
                "partner_id": partner.id,
                "gateway_id": self.g1.id,
                "gateway_token": "DO.2000000000000000009",
                "whatsapp_user_id": "DO.2000000000000000009",
            }
        )
        self.env["mail.whatsapp.consent"].create(
            {
                "company_id": self.c1.id,
                "whatsapp_user_id": "DO.2000000000000000009",
                "state": "opt_in",
                "source": "web_form",
            }
        )
        code = self._template(
            "Código",
            "authentication",
            "Su código es {{1}}.",
            "300000000000009",
            template_name="login_code",
        )
        self._blocked(partner, "whatsapp_bsuid", template=code)

    # ------------------------------------------------------------
    # R90: failed status; R91: replies
    # ------------------------------------------------------------

    def _sent_to_p1(self):
        w1 = self._w1_p1()
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.run_send_job()
        return self.traces(self.ws1, self.p1)

    def test_r90_failed_status(self):
        """R90, R92: a ``failed`` status bounces the trace for 131026 and
        activates the "failed" child."""
        trace = self._sent_to_p1()
        errors = [
            {
                "code": 131026,
                "title": "Message undeliverable",
                "error_data": {"details": "Not a WhatsApp user"},
            }
        ]
        with self.at(NOON + HOUR):
            self.webhook(self.S("wamid.OUT1", "failed", errors=errors))
        self.assertEqual(trace.trace_status, "bounce")
        self.assertEqual(trace.failure_type, "unknown")
        self.assertEqual(trace.failure_reason, "[131026] Not a WhatsApp user")
        self._assert_failed_children(self.p1)

    def test_r91_quoted_reply(self):
        """R91: a reply quoting the automation message marks its trace, even
        after 72 hours; a reply counts as a read."""
        trace = self._sent_to_p1()
        later = NOON + 4 * DAY
        with self.at(later):
            self.webhook(
                self.M(
                    text="Sí",
                    id_="wamid.IN20",
                    ts=timestamp(later),
                    context={"id": "wamid.OUT1"},
                )
            )
        self.assertEqual(trace.trace_status, "reply")
        self.assertEqual(trace.reply_datetime, later)
        self.assertEqual(trace.open_datetime, later)
        ws2_p1 = self.record_step(self.ws2, self.p1)
        self.assertEqual(ws2_p1.scheduled_date, later)
        self.assertEqual(self.record_step(self.ws4, self.p1).state, "rejected")

    def test_r91_unquoted_reply_after_72_hours(self):
        """R91 (Q14): a reply that quotes nothing, more than 72 hours after
        the message, marks nothing."""
        trace = self._sent_to_p1()
        later = NOON + 3 * DAY + MINUTE
        with self.at(later):
            self.webhook(self.M(text="Hola", id_="wamid.IN21", ts=timestamp(later)))
        self.assertEqual(trace.trace_status, "pending")
        self.assertFalse(trace.reply_datetime)
        self.assertFalse(self.record_step(self.ws2, self.p1).scheduled_date)

    def test_r91_reply_to_another_message_does_not_count(self):
        """R91: an incoming message in another conversation marks nothing."""
        trace = self._sent_to_p1()
        with self.at(NOON + HOUR):
            self.webhook(
                self.M(
                    from_="18095550199",
                    text="Hola",
                    id_="wamid.IN22",
                    ts=timestamp(NOON + HOUR),
                    user_id=False,
                    name="Otra Persona",
                )
            )
        self.assertEqual(trace.trace_status, "pending")
