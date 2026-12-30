# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 42 (cut-off, R87) and 43 (pacing, R89), and the send
job's time budget (R88)."""

from unittest.mock import patch

from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import DAY, MINUTE, NOON, SEND_JOB, AutomationWhatsAppCase, timestamp

BATCH_SIZE = "automation_oca_mass_mailing.step_batch_size"
LOGGER = "odoo.addons.automation_oca_whatsapp.models.mail_notification"


class SimulatedKill(BaseException):
    """Stands for SIGKILL or Odoo's time limit: not an ``Exception``."""


@tagged("post_install", "-at_install")
class TestVolume(AutomationWhatsAppCase):
    def setUp(self):
        super().setUp()
        self.contacts = self.create_contacts()
        self.w2, self.ws1, self.ws2, self.ws3, self.ws4 = self.create_w1(
            self.contacts, name="Order notice W2"
        )

    def _steps(self, state):
        return self.env["automation.record.step"].search(
            [("configuration_step_id", "=", self.ws1.id), ("state", "=", state)]
        )

    def _numbers_called(self):
        return sorted(call["json"]["to"] for call in self.meta.message_calls())

    def test_42_cut_off_and_rerun(self):
        """Test 42 (R87): a cut-off in the second batch keeps the first batch
        whole and nothing of the second; the rerun sends each message once."""
        self.env["ir.config_parameter"].sudo().set_param(BATCH_SIZE, "2")
        Step = self.registry["automation.record.step"]
        original = Step._commit_step_batch
        commits = []

        def boundary(steps, processed, *args, **kwargs):
            if commits:
                raise SimulatedKill("cut off in the second batch")
            result = original(steps, processed, *args, **kwargs)
            # Stands for the commit: the state a kill would leave.
            commits.append(self.env.cr.savepoint())
            return result

        with self.at(NOON):
            self.enrol(self.w2)
            killed = False
            with patch.object(Step, "_commit_step_batch", boundary):
                try:
                    self.run_step_job()
                except SimulatedKill:
                    killed = True
            self.assertTrue(killed, "the job was cut off")
            self.assertEqual(len(commits), 1)
            commits[-1].rollback()
            self.env.invalidate_all(flush=False)

            done = self._steps("done")
            scheduled = self._steps("scheduled")
            self.assertEqual(len(done), 2)
            self.assertEqual(len(scheduled), 3)
            for record_step in done:
                trace = record_step.mailing_trace_ids
                self.assertEqual(len(trace), 1)
                self.assertEqual(trace.trace_status, "outgoing")
                notification = trace.whatsapp_notification_id
                self.assertEqual(notification.notification_status, "ready")
                self.assertEqual(len(notification._whatsapp_siblings()), 2)
            self.assertFalse(scheduled.mailing_trace_ids)
            documents = scheduled.record_id.mapped("res_id")
            self.assertFalse(
                self.env["mail.message"].search_count(
                    [
                        ("model", "=", "res.partner"),
                        ("res_id", "in", documents),
                        ("gateway_type", "=", "whatsapp"),
                    ]
                )
            )
            self.assertEqual(self.meta.calls, [])

            self.run_step_job()
            self.run_send_job()
        self.assertEqual(len(self._steps("done")), 5)
        self.assertEqual(
            self._numbers_called(),
            [f"+180955501{11 + index}" for index in range(5)],
        )
        traces = self.traces(self.ws1)
        self.assertEqual(len(traces), 5)
        self.assertEqual(set(traces.mapped("trace_status")), {"pending"})

    def _pace(self, rate=2, daily=3):
        self.g1.write(
            {
                "whatsapp_automation_rate": rate,
                "whatsapp_automation_daily_limit": daily,
            }
        )

    def _calls_per_run(self, moments):
        counts = []
        for moment in moments:
            before = len(self.meta.message_calls())
            with self.at(moment):
                self.run_send_job()
            counts.append(len(self.meta.message_calls()) - before)
        return counts

    def test_43_pacing(self):
        """Test 43 (R89): two messages a minute and three new recipients a
        day; held messages stay queued and leave when the limits allow."""
        self._pace()
        with self.at(NOON):
            self.enrol(self.w2)
            self.run_step_job()
        moments = [NOON + index * MINUTE for index in range(4)]
        self.assertEqual(self._calls_per_run(moments), [2, 1, 0, 0])
        traces = self.traces(self.ws1)
        waiting = traces.filtered(lambda t: t.trace_status == "outgoing")
        self.assertEqual(len(waiting), 2)
        queued = waiting.whatsapp_notification_id.mapped("whatsapp_queued_date")
        self.assertTrue(all(queued))
        self.assertFalse(
            traces.filtered(lambda t: t.trace_status in ("error", "bounce", "cancel"))
        )
        # the job wakes itself when the daily limit frees a place
        self.assertTrue(self.send_job_triggers(call_at=NOON + DAY))
        self.assertEqual(
            self._calls_per_run([NOON + DAY + MINUTE / 60]), [2]
        )
        self.assertEqual(set(traces.mapped("trace_status")), {"pending"})
        self.assertEqual(
            self._numbers_called(),
            [f"+180955501{11 + index}" for index in range(5)],
        )

    def test_43_pacing_open_window(self):
        """Test 43 (R89): a message to a conversation whose service window is
        open does not count against the daily limit."""
        self._pace()
        at_1100 = NOON.replace(hour=11)
        with self.at(at_1100):
            self.webhook(
                self.M(
                    from_="18095550111",
                    id_="wamid.INW01",
                    ts=timestamp(at_1100),
                    text="Hola",
                    name="WA Uno",
                    user_id=False,
                )
            )
        with self.at(NOON):
            self.enrol(self.w2)
            self.run_step_job()
        moments = [NOON + index * MINUTE for index in range(4)]
        self.assertEqual(self._calls_per_run(moments), [2, 2, 0, 0])
        self.assertEqual(
            self._numbers_called(),
            [f"+180955501{11 + index}" for index in range(4)],
        )

    def test_43_rate_trigger(self):
        """R89: when the rate holds messages, the job wakes itself for the
        moment a place frees up."""
        self._pace(rate=2, daily=0)
        with self.at(NOON):
            self.enrol(self.w2)
            self.run_step_job()
        self.assertEqual(self._calls_per_run([NOON]), [2])
        self.assertTrue(self.send_job_triggers(call_at=NOON + MINUTE))
        self.assertEqual(
            self._calls_per_run([NOON + MINUTE, NOON + 2 * MINUTE]), [2, 1]
        )

    def test_r88_time_budget(self):
        """R88: past its time budget the job stops and wakes itself for now."""
        with self.at(NOON):
            self.enrol(self.w2)
            self.run_step_job()
            self.send_job_triggers().unlink()
            with patch(
                "odoo.addons.automation_oca_whatsapp.models.mail_notification."
                "SEND_TIME_BUDGET",
                -1,
            ):
                self.assertEqual(self._calls_per_run([NOON]), [1])
            self.assertTrue(self.send_job_triggers(call_at=NOON))
            self.assertEqual(self._calls_per_run([NOON]), [4])
        self.assertEqual(self.env.ref(SEND_JOB).interval_type, "minutes")

    def test_r88_one_failure_does_not_block_the_queue(self):
        """R88 (our design): a message that cannot be handed over fails alone,
        with its trace; the others of the queue still leave."""
        Notification = self.registry["mail.notification"]
        original = Notification._automation_whatsapp_hand
        first = []

        def hand(notification, *args, **kwargs):
            if not first:
                first.append(notification.id)
                raise ValueError("simulated failure")
            return original(notification, *args, **kwargs)

        with self.at(NOON):
            self.enrol(self.w2)
            self.run_step_job()
            with (
                patch.object(Notification, "_automation_whatsapp_hand", hand),
                mute_logger(LOGGER),
            ):
                self.assertEqual(self._calls_per_run([NOON]), [4])
        failed = self.env["mail.notification"].browse(first)
        self.assertEqual(failed.notification_status, "exception")
        self.assertFalse(failed.whatsapp_queued_date)
        traces = self.traces(self.ws1)
        self.assertEqual(
            sorted(traces.mapped("trace_status")),
            ["error", "pending", "pending", "pending", "pending"],
        )
