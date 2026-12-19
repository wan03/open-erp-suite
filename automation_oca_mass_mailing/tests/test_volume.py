# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 28 to 33: sending at volume (section G, issue #34).

Fixture F3: ``n`` leads "Vol 0001", "Vol 0002"... created in one call, and
automation A13 "Volume": V1 email (MT1), root, at once; V2 server action
"Mark reached", one day after V1."""

import logging
import sys
import time
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import LockError
from odoo.tests import tagged
from odoo.tools import email_normalize, mute_logger

from odoo.addons.mail.tests.common import mail_new_test_user

from .common import DAY, STEP_JOB_CRON, T0
from .common import AutomationMassMailingCase as Case

_logger = logging.getLogger(__name__)
BATCH_SIZE = "automation_oca_mass_mailing.step_batch_size"
TIME_BUDGET = "automation_oca_mass_mailing.step_time_budget"


class SimulatedKill(BaseException):
    """Stands for SIGKILL or Odoo's time limit: not an ``Exception``."""


@tagged("post_install", "-at_install")
class TestVolume(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.action_mark_reached = cls.env["ir.actions.server"].create(
            {
                "name": "Mark reached",
                "state": "code",
                "model_id": cls.model_lead.id,
                "code": "records.write({'priority': '2'})",
            }
        )
        # An automation manager who can read leads, to press the run button.
        cls.user_runner = mail_new_test_user(
            cls.env,
            login="automation_runner",
            name="Rafa Runner",
            email="rafa.runner@example.com",
            groups="base.group_user,automation_oca.group_automation_manager,"
            "sales_team.group_sale_salesman_all_leads",
        )

    # ------------------------------------------------------------
    # Fixture F3 and automation A13
    # ------------------------------------------------------------

    def _create_f3(self, size, moment=T0):
        """F3 with ``size`` leads, and A13 started and enrolled at
        ``moment`` (``None``: the current time)."""
        leads = self.env["crm.lead"].create(
            [
                {
                    "name": f"Vol {index:04d}",
                    "email_from": f"vol{index:04d}@example.com",
                    "type": "lead",
                    "country_id": self.country_us.id,
                    "company_id": False,
                }
                for index in range(1, size + 1)
            ]
        )
        a13 = self._create_configuration(
            "Volume", domain="[('name', '=like', 'Vol %')]"
        )
        v1 = self._create_step(a13, "Volume note", "mail")
        v2 = self._create_step(
            a13,
            "Mark reached",
            "action",
            parent=v1,
            trigger_interval=1,
            trigger_interval_type="days",
            server_action_id=self.action_mark_reached.id,
        )
        if moment:
            with self.at(moment):
                a13.start_automation()
                a13.run_automation()
        else:
            a13.start_automation()
            a13.run_automation()
        self.assertEqual(len(self._steps(v1)), size)
        return leads, a13, v1, v2

    def _steps(self, config_step, state=None):
        domain = [("configuration_step_id", "=", config_step.id)]
        if state:
            domain.append(("state", "=", state))
        return self.env["automation.record.step"].search(domain)

    def _count_v1(self, v1):
        """(V1 steps done, traces on V1's step mailing, emails of V1 steps,
        V1 steps still scheduled that have a trace)."""
        Step = self.env["automation.record.step"]
        return (
            Step.search_count(
                [("configuration_step_id", "=", v1.id), ("state", "=", "done")]
            ),
            self.env["mailing.trace"].search_count(
                [("mass_mailing_id", "=", v1.mailing_id.id)]
            ),
            self.env["mail.mail"]
            .sudo()
            .search_count(
                [("automation_record_step_id.configuration_step_id", "=", v1.id)]
            ),
            Step.search_count(
                [
                    ("configuration_step_id", "=", v1.id),
                    ("state", "=", "scheduled"),
                    ("mailing_trace_ids", "!=", False),
                ]
            ),
        )

    def _step_job_triggers_due(self, after_id=0):
        """Triggers of the step job at or before now, created after
        ``after_id``."""
        return (
            self.env["ir.cron.trigger"]
            .sudo()
            .search(
                [
                    ("cron_id", "=", self.env.ref(STEP_JOB_CRON).id),
                    ("call_at", "<=", fields.Datetime.now()),
                    ("id", ">", after_id),
                ]
            )
        )

    def _last_trigger_id(self):
        return (
            self.env["ir.cron.trigger"].sudo().search([], order="id desc", limit=1).id
        )

    def _patch_batch_boundary(self, before=None, after=None):
        """Patch the module's batch-boundary method (Data), to observe or
        interrupt the step job there."""
        Step = self.registry["automation.record.step"]
        original = Step._commit_step_batch

        def boundary(steps, processed, *args, **kwargs):
            if before:
                before(processed)
            result = original(steps, processed, *args, **kwargs)
            if after:
                after(processed)
            return result

        return patch.object(Step, "_commit_step_batch", boundary)

    def _patch_rendering(self, raise_for, exception):
        """Make the rendering of the emails raise for the given documents."""
        Composer = self.registry["mail.compose.message"]
        original = Composer._prepare_mail_values

        def prepare_mail_values(composer, res_ids):
            if set(res_ids) & set(raise_for.ids):
                raise exception(f"rendering refused for {raise_for.ids}")
            return original(composer, res_ids)

        return patch.object(Composer, "_prepare_mail_values", prepare_mail_values)

    def _addresses_sent(self):
        """The normalised recipients of the emails handed to the (mock) mail
        server, one entry per email."""
        return sorted(
            email_normalize(address)
            for mail in self._mails
            for address in mail["email_to"]
        )

    # ------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------

    def test_at28_run_button_and_run_at_once(self):
        """AT-28 (R47, R48, R53): the run button and a step run at once queue
        their email and wake the mail queue; nothing is handed to the mail
        server by the step itself."""
        a14 = self._create_configuration(
            "Run now", domain="[('email_from', '=', 'ben@example.com')]"
        )
        w1 = self._create_step(a14, "Now", "mail")
        with self.mock_mail_gateway(), self.at(T0):
            a14.start_automation()
            a14.run_automation()
            record_step = self._steps(w1)
            self.assertEqual(record_step.state, "scheduled")
            record_step.with_user(self.user_runner).action_run()
            mail = self.env["mail.mail"].search(
                [("model", "=", "crm.lead"), ("res_id", "=", self.lead_2.id)]
            )
            self.assertEqual(len(mail), 1)
            self.assertEqual(mail.state, "outgoing")
            self.assertFalse(self._mails, "no email handed to the mail server")
            trace = self.traces(w1, self.lead_2)
            self.assertEqual(trace.trace_status, "outgoing")
            self.assertEqual(record_step.state, "done")
            self.assertTrue(self.mail_queue_triggers(call_at=T0))
            self.process_mail_queue()
        self.assertEqual(self._addresses_sent(), ["ben@example.com"])
        self.assertEqual(trace.trace_status, "sent")

        # A15: a step with a negative delay runs at once, at enrolment.
        a15 = self._create_configuration(
            "At once", domain="[('email_from', '=', 'cleo@example.com')]"
        )
        w2 = self._create_step(a15, "Now", "mail", trigger_interval=-1)
        with self.mock_mail_gateway(), self.at(T0):
            a15.start_automation()
            a15.run_automation()
            record_step = self._steps(w2)
            self.assertEqual(record_step.state, "done", "it ran at once")
            mail = self.env["mail.mail"].search(
                [("model", "=", "crm.lead"), ("res_id", "=", self.lead_3.id)]
            )
            self.assertEqual(mail.state, "outgoing")
            self.assertFalse(self._mails, "no email handed to the mail server")
            self.assertTrue(self.mail_queue_triggers(call_at=T0))

    def test_at28_run_button_locked(self):
        """R53: the run button raises Community's lock error when another
        transaction holds the participant step; ``run`` called from code
        skips it."""
        a14 = self._create_configuration(
            "Run now", domain="[('email_from', '=', 'ben@example.com')]"
        )
        w1 = self._create_step(a14, "Now", "mail")
        with self.mock_mail_gateway(), self.at(T0):
            a14.start_automation()
            a14.run_automation()
            record_step = self._steps(w1)
            Step = self.registry["automation.record.step"]

            # Another transaction holds the row. The test transaction is never
            # committed, so no other connection can see the row to lock it
            # (I4 does that on a real server): make Community's lock queries
            # answer as they do for a row held elsewhere.
            def try_lock_for_update(records, **kwargs):
                return records.browse()

            def lock_for_update(records, **kwargs):
                raise LockError("Cannot grab a lock on records")

            with (
                patch.object(Step, "try_lock_for_update", try_lock_for_update),
                patch.object(Step, "lock_for_update", lock_for_update),
            ):
                with self.assertRaises(LockError):
                    record_step.with_user(self.user_runner).action_run()
                self.assertFalse(record_step.run())
                self.run_step_job()
            self.assertEqual(record_step.state, "scheduled")
            self.assertFalse(record_step.mailing_trace_ids)
            self.assertFalse(
                self.env["mail.mail"].search(
                    [("model", "=", "crm.lead"), ("res_id", "=", self.lead_2.id)]
                )
            )
            # Released: the job takes it.
            self.run_steps()
        self.assertEqual(record_step.state, "done")
        self.assertEqual(len(record_step.mailing_trace_ids), 1)

    @mute_logger(
        "odoo.addons.automation_oca_mass_mailing.models.automation_record_step"
    )
    def test_at29_partial_failure(self):
        """AT-29 (R50, R54): the rendering fails for L2 only. L1 and L3 get
        their email; L2's step is in error and left nothing behind. A retry
        sends exactly one email."""
        a16 = self._create_configuration(
            "Partial failure", domain="[('type', '=', 'lead')]"
        )
        e1 = self._create_step(a16, "Hello", "mail")
        e2 = self._create_step(
            a16,
            "Later",
            "action",
            parent=e1,
            trigger_interval=1,
            trigger_interval_type="days",
            server_action_id=self.action_mark_reached.id,
        )
        with self.mock_mail_gateway(), self.at(T0):
            a16.start_automation()
            a16.run_automation()
            with self._patch_rendering(self.lead_2, ValueError):
                self.run_steps()
            for lead in (self.lead_1, self.lead_3):
                self.sent_email(lead.email_from)
                self.assertEqual(self.traces(e1, lead).trace_status, "sent")
                self.assertEqual(self.record_step(e1, lead).state, "done")
            step_l2 = self.record_step(e1, self.lead_2)
            self.assertEqual(step_l2.state, "error")
            self.assertIn("ValueError", step_l2.error_trace)
            self.assertFalse(
                self.env["mail.mail"].search(
                    [("model", "=", "crm.lead"), ("res_id", "=", self.lead_2.id)]
                )
            )
            self.assertFalse(self.traces(e1, self.lead_2))
            self.assertFalse(self.record_step(e2, self.lead_2))

            step_l2.retry()
            self.run_steps()
        self.assertEqual(
            len([m for m in self._mails if "ben@example.com" in str(m["email_to"])]), 1
        )
        self.assertEqual(len(self.traces(e1, self.lead_2)), 1)
        self.assertEqual(step_l2.state, "done")

    @mute_logger(
        "odoo.addons.automation_oca_mass_mailing.models.automation_record_step"
    )
    def test_at29_failure_after_the_email(self):
        """R50: a step that fails after its email and trace were created
        (here, while creating its children) keeps neither; it is in error
        with the traceback, and a retry sends exactly one email."""
        a16 = self._create_configuration(
            "Late failure", domain="[('type', '=', 'lead')]"
        )
        e1 = self._create_step(a16, "Hello", "mail")
        self._create_step(
            a16,
            "Later",
            "action",
            parent=e1,
            trigger_interval=1,
            trigger_interval_type="days",
            server_action_id=self.action_mark_reached.id,
        )
        Step = self.registry["automation.record.step"]
        original = Step._fill_childs
        lead_2 = self.lead_2

        def fill_childs(steps, **kwargs):
            if steps.record_id.res_id == lead_2.id:
                raise ValueError("children refused")
            return original(steps, **kwargs)

        with self.mock_mail_gateway(), self.at(T0):
            a16.start_automation()
            a16.run_automation()
            with patch.object(Step, "_fill_childs", fill_childs):
                self.run_steps()
            step_l2 = self.record_step(e1, lead_2)
            self.assertEqual(step_l2.state, "error")
            self.assertIn("children refused", step_l2.error_trace)
            self.assertFalse(
                self.env["mail.mail"].search(
                    [("model", "=", "crm.lead"), ("res_id", "=", lead_2.id)]
                ),
                "the email of the failed run is rolled back",
            )
            self.assertFalse(self.traces(e1, lead_2))
            self.assertFalse(
                [m for m in self._mails if "ben@example.com" in str(m["email_to"])]
            )
            self.assertEqual(len(self.traces(e1)), 2, "L1 and L3 kept theirs")
            step_l2.retry()
            self.run_steps()
        self.assertEqual(
            len([m for m in self._mails if "ben@example.com" in str(m["email_to"])]), 1
        )
        self.assertEqual(len(self.traces(e1, lead_2)), 1)

    def test_at30_batches(self):
        """AT-30 (R49, R51, R48): 300 due steps run in three batches of 100;
        at each boundary, the steps done, their traces and their emails match,
        and no scheduled step has a trace."""
        _leads, _a13, v1, v2 = self._create_f3(300)
        calls, counts = [], []

        def before(processed):
            calls.append(processed)
            counts.append(self._count_v1(v1))

        with (
            self.mock_mail_gateway(),
            self.at(T0),
            self._patch_batch_boundary(before=before),
        ):
            self.run_step_job()
            self.assertFalse(self._mails, "no email handed during the job")
        self.assertEqual(calls, [100, 100, 100])
        self.assertEqual(
            counts, [(100, 100, 100, 0), (200, 200, 200, 0), (300, 300, 300, 0)]
        )
        children = self._steps(v2)
        self.assertEqual(len(children), 300)
        self.assertEqual(set(children.parent_id.ids), set(self._steps(v1).ids))
        self.assertEqual(set(children.mapped("scheduled_date")), {T0 + DAY})
        self.assertEqual(set(children.mapped("state")), {"scheduled"})
        self.assertTrue(self.mail_queue_triggers(call_at=T0))

    def _check_default_batch_size(self, value):
        self.env["ir.config_parameter"].sudo().set_param(BATCH_SIZE, value)
        self._create_f3(300)
        calls = []
        with (
            self.mock_mail_gateway(),
            self.at(T0),
            self._patch_batch_boundary(before=calls.append),
        ):
            self.run_step_job()
        self.assertEqual(calls, [100, 100, 100])

    def test_at30_batch_size_not_an_integer(self):
        """AT-30 (R51): a batch size of "abc" means 100."""
        self._check_default_batch_size("abc")

    def test_at30_batch_size_zero(self):
        """AT-30 (R51): a batch size of "0" means 100."""
        self._check_default_batch_size("0")

    def test_at31_time_budget(self):
        """AT-31 (R52): the job stops starting batches when its budget is
        spent, after at least one batch, and triggers itself; a budget of 0
        means no budget."""
        _leads, _a13, v1, _v2 = self._create_f3(300, moment=None)
        params = self.env["ir.config_parameter"].sudo()
        params.set_param(BATCH_SIZE, "50")
        params.set_param(TIME_BUDGET, "0.001")
        with self.mock_mail_gateway():
            last_trigger = self._last_trigger_id()
            self.run_step_job()
            self.assertEqual(len(self._steps(v1, "done")), 50)
            self.assertEqual(len(self._steps(v1, "scheduled")), 250)
            self.assertTrue(self._step_job_triggers_due(after_id=last_trigger))
            self.run_step_job()
            self.assertEqual(len(self._steps(v1, "done")), 100)
            params.set_param(TIME_BUDGET, "0")
            last_trigger = self._last_trigger_id()
            self.run_step_job()
            self.assertEqual(len(self._steps(v1, "done")), 300)
            self.assertFalse(self._step_job_triggers_due(after_id=last_trigger))

    def test_at32_cut_off_and_rerun(self):
        """AT-32 (R49, R50, R55): a cut-off in the second batch keeps the first
        batch whole and nothing of the second; the rerun sends exactly one
        email per lead."""
        leads, _a13, v1, _v2 = self._create_f3(300)
        commits = []

        def commit(_processed):
            # Stands for the commit: the state a kill would leave.
            commits.append(self.env.cr.savepoint())

        vol_0150 = leads.filtered(lambda lead: lead.name == "Vol 0150")
        with self.mock_mail_gateway(), self.at(T0):
            # Not assertRaises: Odoo's rolls back a savepoint of its own, taken
            # before the "commits", which would drop them.
            killed = False
            with (
                self._patch_batch_boundary(after=commit),
                self._patch_rendering(vol_0150, SimulatedKill),
            ):
                try:
                    self.run_step_job()
                except SimulatedKill:
                    killed = True
            self.assertTrue(killed, "the job was cut off")
            self.assertEqual(len(commits), 1)
            commits[-1].rollback()
            self.env.invalidate_all(flush=False)
            self.assertEqual(self._count_v1(v1), (100, 100, 100, 0))
            scheduled = self._steps(v1, "scheduled")
            self.assertEqual(len(scheduled), 200)
            self.assertFalse(scheduled.mailing_trace_ids)
            self.assertFalse(
                self.env["mail.mail"]
                .sudo()
                .search_count([("automation_record_step_id", "in", scheduled.ids)])
            )
            self.assertFalse(self._steps(v1, "error"))
            self.assertFalse(self._mails)

            self.run_steps()
        self.assertEqual(len(self._steps(v1, "done")), 300)
        self.assertEqual(
            self._addresses_sent(),
            sorted(leads.mapped("email_from")),
        )
        traces = self.traces(v1)
        self.assertEqual(len(traces), 300)
        self.assertEqual(set(traces.mapped("trace_status")), {"sent"})

    def test_at33_throughput(self):
        """AT-33 (R54): one call of the step job queues the emails of 2,000
        due steps in under 50 s, leaving no step due; the mail queue then
        sends 2,000 emails, one per address."""
        leads, _a13, v1, _v2 = self._create_f3(2000)
        with self.mock_mail_gateway():
            self.env.invalidate_all()
            last_trigger = self._last_trigger_id()
            started = time.monotonic()
            self.run_step_job()
            self.env.flush_all()
            elapsed = time.monotonic() - started
            _logger.info("AT-33: one call of the step job took %.1f s", elapsed)
            # The 50 s bound is meaningful only without a tracer: under CI's
            # coverage run (sys.gettrace() set) the same call takes longer on a
            # loaded host. Verified on a real multi-worker server: 20.9 s.
            if sys.gettrace() is None:
                self.assertLess(elapsed, 50, f"the step job took {elapsed:.1f} s")
            self.assertFalse(self._steps(v1, "scheduled"))
            self.assertFalse(self._step_job_triggers_due(after_id=last_trigger))
            mails = (
                self.env["mail.mail"]
                .sudo()
                .search(
                    [("automation_record_step_id.configuration_step_id", "=", v1.id)]
                )
            )
            self.assertEqual(len(mails), 2000)
            self.assertEqual(set(mails.mapped("state")), {"outgoing"})
            traces = self.traces(v1)
            self.assertEqual(len(traces), 2000)
            self.assertEqual(set(traces.mapped("trace_status")), {"outgoing"})
            self.assertFalse(self._mails, "no email handed during the job")

            self.process_mail_queue()
        self.assertEqual(len(self._mails), 2000)
        self.assertEqual(
            self._addresses_sent(),
            sorted(leads.mapped("email_from")),
        )
        self.env.invalidate_all()
        self.assertEqual(set(traces.mapped("trace_status")), {"sent"})
