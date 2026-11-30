# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.5 and 10.9: statuses, failures and retries (R50-R58, R73)."""

import logging
from datetime import datetime

import requests

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import WhatsAppCommon

SERVICE_LOG = "odoo.addons.mail_gateway_whatsapp_document.models.mail_gateway_whatsapp"


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestStatus(WhatsAppCommon):
    def notifications(self, wamid="wamid.OUT1"):
        return self.env["mail.notification"].search(
            [("gateway_message_id", "=", wamid)]
        )

    def document_notification(self):
        message = self.comments(self.p1)[-1]
        return self.gateway_notifications(message)

    def cron(self):
        self.env["mail.notification"]._cron_whatsapp_retry()
        self.env.invalidate_all()

    def test_25_statuses(self):
        """Test 25 (R50, R52): statuses reach both notifications and never go
        backwards; unknown statuses and wamids are ignored."""
        self.send_template(self.p1, self.t1)
        self.post_webhook(self.S("wamid.OUT1", "delivered"))
        notifications = self.notifications()
        self.assertEqual(len(notifications), 2)
        self.assertEqual(set(notifications.mapped("whatsapp_status")), {"delivered"})
        self.post_webhook(self.S("wamid.OUT1", "read"))
        self.assertEqual(set(notifications.mapped("whatsapp_status")), {"read"})
        self.post_webhook(self.S("wamid.OUT1", "delivered"))
        self.assertEqual(set(notifications.mapped("whatsapp_status")), {"read"})
        notifications.write({"whatsapp_status": "delivered"})
        response = self.post_webhook(self.S("wamid.OUT1", "read", recipient_id=False))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(notifications.mapped("whatsapp_status")), {"read"})
        self.assertEqual(
            self.post_webhook(self.S("wamid.OUT1", "played")).status_code, 200
        )
        self.assertEqual(
            self.post_webhook(self.S("wamid.UNKNOWN", "read")).status_code, 200
        )
        self.assertEqual(set(notifications.mapped("whatsapp_status")), {"read"})

    def test_26_failed_status(self):
        """Test 26 (R51): a failed status fails both notifications, no retry."""
        self.send_template(self.p1, self.t1)
        errors = [
            {
                "code": 131049,
                "title": "Not delivered",
                "message": "Not delivered",
                "error_data": {"details": "Healthy ecosystem"},
            }
        ]
        self.post_webhook(self.S("wamid.OUT1", "failed", errors))
        notifications = self.notifications()
        self.assertEqual(len(notifications), 2)
        for notification in notifications:
            self.assertEqual(notification.notification_status, "exception")
            self.assertEqual(notification.failure_type, "unknown")
            self.assertEqual(notification.failure_reason, "[131049] Healthy ecosystem")
            self.assertEqual(notification.whatsapp_error_code, 131049)
            self.assertFalse(notification.whatsapp_next_retry_date)

    def test_27_retry_temporary_error(self):
        """Test 27 (R53, R55, R56): a temporary error is retried a minute later
        with the same body; both notifications are then sent."""
        self.meta.queue_error(130429, "Rate limit hit", "Throughput")
        self.send_template(self.p1, self.t1)
        notification = self.document_notification()
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(notification.whatsapp_retry_count, 1)
        self.assertEqual(
            notification.whatsapp_next_retry_date, datetime(2026, 12, 1, 12, 1)
        )
        self.assertTrue(
            notification.failure_reason.startswith("Retrying (attempt 1 of 3)")
        )
        first_body = self.meta.bodies()[0]
        with freeze_time("2026-12-01 12:00:30"):
            self.cron()
        self.assertEqual(len(self.meta.message_calls()), 1)
        with freeze_time("2026-12-01 12:01:00"):
            self.cron()
        self.assertEqual(len(self.meta.message_calls()), 2)
        self.assertEqual(self.meta.bodies()[1], first_body)
        notifications = self.notifications()
        self.assertEqual(len(notifications), 2)
        for notification in notifications:
            self.assertEqual(notification.notification_status, "sent")
            self.assertFalse(notification.failure_reason)
            self.assertFalse(notification.whatsapp_next_retry_date)

    def test_28_retry_gives_up(self):
        """Test 28 (R55): three retries at 1, 4 and 16 minutes, then stop."""
        for _i in range(4):
            self.meta.queue_error(131056, "Pair rate limit", "Too many messages")
        self.send_template(self.p1, self.t1)
        for moment in ("12:01:00", "12:05:00", "12:21:00"):
            with freeze_time(f"2026-12-01 {moment}"):
                self.cron()
        self.assertEqual(len(self.meta.message_calls()), 4)
        notification = self.document_notification()
        self.assertEqual(notification.notification_status, "exception")
        self.assertTrue(notification.failure_reason.startswith("[131056] "))
        self.assertFalse(notification.whatsapp_next_retry_date)
        self.assertEqual(notification.whatsapp_retry_count, 3)
        with freeze_time("2026-12-01 13:00:00"):
            self.cron()
        self.assertEqual(len(self.meta.message_calls()), 4)

    def test_29_retry_same_values_and_checks(self):
        """Test 29 (R56): a retry keeps the first values and checks consent
        again."""
        self.meta.queue_error(130429, "Rate limit hit", "Throughput")
        self.send_template(self.p1, self.t1)
        self.p1.name = "Ana P. Rosario"
        with freeze_time("2026-12-01 12:01:00"):
            self.cron()
        parameters = self.meta.bodies()[-1]["template"]["components"][0]["parameters"]
        self.assertEqual(parameters[0]["text"], "Ana Pérez")
        # second case: the person opts out before the retry
        self.meta.queue_error(130429, "Rate limit hit", "Throughput")
        self.send_template(self.p1, self.t1)
        self.k1.state = "opt_out"
        calls = len(self.meta.calls)
        with freeze_time("2026-12-01 12:01:00"):
            self.cron()
        self.assertEqual(len(self.meta.calls), calls)
        notification = self.document_notification()
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(
            notification.failure_reason,
            "This person opted out of WhatsApp messages from Demo Company.",
        )
        self.assertFalse(notification.whatsapp_next_retry_date)

    def test_30_permanent_errors_and_timeout(self):
        """Test 30 (R53, R54): permanent errors are not retried, a timeout is."""
        for code in (131026, 190):
            self.meta.queue_error(code, "Error", "Not possible")
            self.send_template(self.p1, self.t1)
            notification = self.document_notification()
            self.assertEqual(notification.notification_status, "exception")
            self.assertTrue(notification.failure_reason.startswith(f"[{code}] "))
            self.assertEqual(notification.whatsapp_error_code, code)
            self.assertFalse(notification.whatsapp_next_retry_date)
        self.meta.queue_exception(
            requests.exceptions.Timeout(
                "HTTPSConnectionPool(host='graph.facebook.com', port=443): Read "
                "timed out. (url: /v27.0/100000000000001/messages?x=TEST-TOKEN)"
            )
        )
        self.send_template(self.p1, self.t1)
        notification = self.document_notification()
        self.assertEqual(notification.notification_status, "exception")
        self.assertFalse(notification.whatsapp_error_code)
        self.assertEqual(notification.whatsapp_retry_count, 1)
        self.assertTrue(notification.whatsapp_next_retry_date)
        self.assertNotIn("TEST-TOKEN", notification.failure_reason)

    def test_31_manual_retry(self):
        """Test 31 (R57): a failed message can be retried by hand, except for
        window and consent failures."""
        self.meta.queue_error(131026, "Not a WhatsApp user", "Unknown")
        self.send_template(self.p1, self.t1)
        notification = self.document_notification()
        self.assertTrue(notification.whatsapp_can_retry)
        notification.with_user(self.agent).action_whatsapp_retry()
        self.env.invalidate_all()
        for notification in self.notifications("wamid.OUT1"):
            self.assertEqual(notification.notification_status, "sent")
        self.assertEqual(len(self.notifications("wamid.OUT1")), 2)
        with freeze_time("2026-12-02 12:00:00"):
            composer = self.composer(self.p1, body="Hola")
            channel = self.conversation()
            message = (
                channel.with_user(self.agent)
                .with_context(mail_post_autofollow_author_skip=True)
                .message_post(
                    body="Hola", message_type="comment", subtype_xmlid="mail.mt_comment"
                )
            )
            self.assertTrue(composer)
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.whatsapp_error_code, 131047)
        self.assertFalse(notification.whatsapp_can_retry)

    def test_46_no_secret_in_logs(self):
        """Test 46 (R73): no log line and no stored request contains the token
        or the app secret."""
        records = []

        class Collect(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Collect(level=logging.DEBUG)
        loggers = [
            logging.getLogger("odoo.addons.mail_gateway_whatsapp_document"),
            logging.getLogger("odoo.addons.mail_gateway_whatsapp"),
            logging.getLogger("odoo.addons.mail_gateway"),
        ]
        levels = [logger.level for logger in loggers]
        for logger in loggers:
            logger.addHandler(handler)
            logger.setLevel(logging.DEBUG)
        try:
            with mute_logger(
                "odoo.addons.mail_gateway_whatsapp_document.controllers.main"
            ):
                body = b'{"object":"whatsapp_business_account","entry":[]}'
                self.post_webhook(raw=body)
                self.post_webhook(raw=body, signature="sha256=00")
            self.send_template(self.p1, self.t1)
            self.meta.queue_error(130429, "Rate limit hit", "Throughput")
            self.send_template(self.p1, self.t1)
            with freeze_time("2026-12-01 12:01:00"):
                self.cron()
        finally:
            for logger, level in zip(loggers, levels, strict=True):
                logger.removeHandler(handler)
                logger.setLevel(level)
        for line in records:
            self.assertNotIn("TEST-TOKEN", line)
            self.assertNotIn("test-app-secret", line)
        requests_stored = self.env["mail.notification"].search(
            [("whatsapp_request", "!=", False)]
        )
        self.assertTrue(requests_stored)
        for notification in requests_stored:
            self.assertNotIn("TEST-TOKEN", str(notification.whatsapp_request))

    @mute_logger(SERVICE_LOG)
    def test_r3_one_failing_status_does_not_stop_others(self):
        """R3: a status that raises is rolled back alone."""
        self.send_template(self.p1, self.t1)
        payload = self.envelope(
            {
                "statuses": [
                    {"id": "wamid.OUT1", "status": "failed", "errors": "oops"},
                    {
                        "id": "wamid.OUT1",
                        "status": "delivered",
                        "timestamp": "1796127000",
                    },
                ]
            }
        )
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        self.assertEqual(
            set(self.notifications().mapped("whatsapp_status")), {"delivered"}
        )
