# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import math
import sys
import time
import traceback
from collections import defaultdict

from psycopg2.extensions import TransactionRollbackError

from odoo import api, fields, models, modules
from odoo.tools import split_every

_logger = logging.getLogger(__name__)

# Section G: system parameters (R51, R52), read with their defaults.
BATCH_SIZE_PARAM = "automation_oca_mass_mailing.step_batch_size"
TIME_BUDGET_PARAM = "automation_oca_mass_mailing.step_time_budget"
DEFAULT_BATCH_SIZE = 100
DEFAULT_TIME_BUDGET = 50.0
MAIL_QUEUE_CRON = "mail.ir_cron_mail_scheduler_action"
STEP_JOB_CRON = "automation_oca.cron_step_execute"
# Context keys: a step is running (its own error handling applies), the
# steps run in a batch of the step job (the batch wakes the mail queue), and
# the step runs in a group (R54): its email and its children are created
# afterwards, with the group's.
RUNNING_KEY = "automation_step_running"
BATCH_KEY = "automation_step_batch"
DEFER_MAIL_KEY = "automation_step_defer_mail"
# Context key read by ``mail.compose.message``: pairs (document id,
# participant step id) of a composer that renders a group of emails (R54).
STEPS_BY_RES_ID_KEY = "automation_record_steps_by_res_id"
# Keys in ``cr.postcommit.data``, which lives until the transaction commits
# or rolls back (savepoints do not clear it).
QUEUED_KEY = "automation_oca_mass_mailing.queued_mails"
WAKE_KEY = "automation_oca_mass_mailing.mail_queue_trigger"


class _GroupFailed(Exception):
    """A step of a group of email steps failed (R54): run them one by one."""


class AutomationRecordStep(models.Model):
    _inherit = "automation.record.step"

    mailing_trace_ids = fields.One2many(
        "mailing.trace", "automation_record_step_id", string="Mailing Traces"
    )

    def _get_last_trace(self, trace_type):
        """The latest trace of the given type (a retry adds one)."""
        traces = self.sudo().mailing_trace_ids.filtered(
            lambda t: t.trace_type == trace_type
        )
        return traces.sorted("id")[-1:]

    # ------------------------------------------------------------
    # SMS steps (R19 to R22)
    # ------------------------------------------------------------

    def _run_sms(self):
        """Send one SMS to the participant's document through Community's mass
        SMS composer, on the step mailing. Test participants send nothing."""
        self.ensure_one()
        if self.is_test:
            return True
        config_step = self.configuration_step_id.sudo()
        config_step._create_step_mailings()
        composer = (
            self.env["sms.composer"]
            .sudo()
            .with_context(active_id=False, active_ids=False, active_model=False)
            .create(self._prepare_sms_composer_values())
        )
        composer._action_send_sms()
        return True

    def _prepare_sms_composer_values(self):
        config_step = self.configuration_step_id.sudo()
        return {
            "composition_mode": "mass",
            "res_model": self.record_id.model,
            "res_ids": repr([self.record_id.res_id]),
            "template_id": config_step.sms_template_id.id,
            "body": config_step.sms_template_id.body,
            "mailing_id": config_step.mailing_id.id,
            "mass_sms_allow_unsubscribe": config_step.sms_allow_unsubscribe,
            "use_exclusion_list": True,
            "mass_force_send": False,
            "mass_keep_log": True,
            "automation_record_step_id": self.id,
        }

    def _get_waiting_children(self, trigger_type):
        return self.child_ids.filtered(
            lambda r: (
                r.trigger_type == trigger_type
                and not r.scheduled_date
                and r.state == "scheduled"
            )
        )

    def _set_sms_clicked(self):
        """R24: a link of the SMS was clicked."""
        self._get_waiting_children("sms_click")._activate()
        self._get_waiting_children("sms_bounce")._reject()

    def _set_sms_bounced(self):
        """R25: the provider reported the number as unreachable."""
        self._get_waiting_children("sms_bounce")._activate()
        self._get_waiting_children("sms_click")._reject()

    def _check_to_execute(self):
        """R23: ``sms_not_clicked`` runs only for an SMS that arrived and was
        not clicked."""
        if self.configuration_step_id.trigger_type == "sms_not_clicked":
            trace = self.parent_id._get_last_trace("sms")
            if not trace:
                # Only test participants send no SMS, hence have no trace.
                return self.is_test and super()._check_to_execute()
            if trace.links_click_datetime or trace.trace_status in (
                "bounce",
                "error",
                "cancel",
            ):
                return False
        return super()._check_to_execute()

    def _get_step_actions(self):
        """R26: Sent, Clicked and Bounced indicators of an SMS step."""
        if self.step_type != "sms":
            return super()._get_step_actions()
        trace = self._get_last_trace("sms")
        bounced = trace.trace_status == "bounce"
        return [
            {
                "icon": "fa fa-commenting-o",
                "name": self.env._("Sent"),
                "done": bool(trace.sent_datetime) and not bounced,
                "color": "text-success",
            },
            {
                "icon": "fa fa-hand-pointer-o",
                "name": self.env._("Clicked"),
                "done": bool(trace.links_click_datetime),
                "color": "text-success",
            },
            {
                "icon": "fa fa-exclamation-circle",
                "name": self.env._("Bounced"),
                "done": bounced,
                "color": "text-danger",
            },
        ]

    # ------------------------------------------------------------
    # Email traces (R31, R32)
    # ------------------------------------------------------------

    def _set_mail_open(self):
        result = super()._set_mail_open()
        self.sudo().mailing_trace_ids.filtered(
            lambda t: t.trace_type == "mail"
        ).set_opened()
        return result

    def _set_mail_clicked(self):
        result = super()._set_mail_clicked()
        self.sudo().mailing_trace_ids.filtered(
            lambda t: t.trace_type == "mail"
        ).set_clicked()
        return result

    # ------------------------------------------------------------
    # Sending at volume (section G, R47 to R55)
    # ------------------------------------------------------------

    def write(self, vals):
        """R53: a serialization failure while a step runs is not the step's
        error. automation_oca records any ``Exception`` of a step as its error,
        from inside its ``except`` block; let that one through instead, so the
        batch is rolled back and run again later."""
        if vals.get("state") == "error" and self.env.context.get(RUNNING_KEY):
            exception = sys.exc_info()[1]
            if isinstance(exception, TransactionRollbackError):
                raise exception
        return super().write(vals)

    def action_run(self):
        """The run button (R53): lock the participant step first, so that a
        step another transaction is running gives Community's lock error."""
        for record_step in self:
            record_step.lock_for_update(allow_referencing=True)
            record_step.run()
        return True

    def run(self, trigger_activity=True):
        """Run the participant step in its own savepoint (R49, R50), after
        locking it (R53). A step that another transaction holds is skipped:
        it stays ``scheduled`` for the step job."""
        self.ensure_one()
        record_step = self
        if self.env.context.get(DEFER_MAIL_KEY):
            # A child run at once sends its own email.
            record_step = self.with_context(**{DEFER_MAIL_KEY: False})
        if record_step.state != "scheduled":
            return self.browse()
        if not record_step.try_lock_for_update(allow_referencing=True):
            return self.browse()
        record_step.invalidate_recordset(["state"])
        if record_step.state != "scheduled":
            return self.browse()
        outermost = not (
            self.env.context.get(RUNNING_KEY) or self.env.context.get(BATCH_KEY)
        )
        children = record_step._run_locked(trigger_activity=trigger_activity)
        if outermost and self._pop_queued_mails():
            # R48: this transaction queued an email; wake the mail queue.
            self._wake_mail_queue()
        return children.with_env(self.env)

    def _run_locked(self, trigger_activity=True):
        """Run a participant step that this transaction holds, inside a
        savepoint. If it fails with an ``Exception``, everything the run
        created is rolled back, then the step is in error with the traceback
        (R50). Any other exception ends the run, as a kill would."""
        self.ensure_one()
        savepoint = self.env.cr.savepoint()
        error_values = None
        try:
            children = super(
                AutomationRecordStep, self.with_context(**{RUNNING_KEY: True})
            ).run(trigger_activity=trigger_activity)
            if self.state == "error":
                # automation_oca caught the exception and kept what the step
                # created before it; keep only its error.
                error_values = {
                    "state": "error",
                    "error_trace": self.error_trace,
                    "processed_on": self.processed_on or fields.Datetime.now(),
                }
            else:
                savepoint.close(rollback=False)
        except TransactionRollbackError:
            savepoint.close(rollback=True)
            raise
        except Exception:
            error_values = {
                "state": "error",
                "error_trace": traceback.format_exc(),
                "processed_on": fields.Datetime.now(),
            }
        except BaseException:
            savepoint.close(rollback=True)
            raise
        if error_values:
            savepoint.close(rollback=True)
            self.write(error_values)
            return self.browse()
        return children.with_env(self.env)

    def _run_mail(self):
        """R47: the email is queued (see ``mail.compose.message``). Inside a
        group (R54), the email is rendered afterwards with the group's other
        emails."""
        if self.env.context.get(DEFER_MAIL_KEY) and not self.is_test:
            self.mail_status = "sent"
            return True
        return super()._run_mail()

    @api.model
    def _cron_automation_steps(self):
        """The step job, in batches (R51), within a time budget (R52), with
        row locks (R53). It replaces automation_oca's single loop over all due
        steps, which committed only at its end."""
        started = time.monotonic()
        batch_size = self._get_step_batch_size()
        time_budget = self._get_step_time_budget()
        due_ids = self.search(
            [
                ("state", "=", "scheduled"),
                ("scheduled_date", "<=", fields.Datetime.now()),
            ],
            order="scheduled_date, id",
        ).ids
        for index, batch_ids in enumerate(split_every(batch_size, due_ids)):
            if index and time_budget and time.monotonic() - started >= time_budget:
                _logger.info(
                    "Automation steps: time budget of %s s spent, %s due steps "
                    "left for the next call",
                    time_budget,
                    len(due_ids) - index * batch_size,
                )
                self._trigger_step_job()
                return
            if not self._run_step_batch(self.browse(batch_ids)):
                self._trigger_step_job()
                return
        self.search(
            [
                ("state", "=", "scheduled"),
                ("expiry_date", "!=", False),
                ("expiry_date", "<=", fields.Datetime.now()),
            ]
        )._expiry()

    @api.model
    def _run_step_batch(self, record_steps):
        """Run one batch of due participant steps, then commit it (R51).

        :return: False if the database reported a concurrent update; the
          batch is then rolled back whole (R53)
        """
        self._pop_queued_mails()
        try:
            with self.env.cr.savepoint():
                locked = record_steps.try_lock_for_update(allow_referencing=True)
                locked.invalidate_recordset(["state"])
                locked = locked.filtered(lambda r: r.state == "scheduled")
                locked._prefetch_documents()
                batch = locked.with_context(**{BATCH_KEY: True})
                children = batch._run_batch_steps()
                children._trigger_activities()
        except TransactionRollbackError:
            _logger.info(
                "Automation steps: concurrent update, batch of %s steps rolled "
                "back and left for the next call",
                len(record_steps),
                exc_info=True,
            )
            return False
        self._commit_step_batch(len(locked), self._pop_queued_mails())
        return True

    @api.model
    def _commit_step_batch(self, processed, queued_mails=0):
        """The batch boundary (R48, R51): wake the mail queue if the batch
        queued an email, and commit the batch with its progress. Tests patch
        this method to observe or interrupt the job here."""
        if queued_mails:
            self._wake_mail_queue()
        if not modules.module.current_test:
            self.env["ir.cron"]._commit_progress(processed=processed)

    def _run_batch_steps(self):
        """Run locked participant steps, with the emails of the same email
        step rendered together (R54).

        :return: the children the steps created
        """
        children = self.browse()
        groups, singles = self._split_for_rendering()
        for group in groups:
            children |= group._run_mail_group()
        for record_step in singles:
            children |= record_step._run_locked(trigger_activity=False)
        return children

    def _split_for_rendering(self):
        """Email steps of real participants, by email step, in groups where
        each document appears once (R54). Other steps, and groups of one, run
        one by one.

        :return: (list of groups, recordset of single steps)
        """
        groups = defaultdict(list)
        singles = self.browse()
        for record_step in self:
            if record_step.step_type != "mail" or record_step.is_test:
                singles |= record_step
                continue
            subgroups = groups[record_step.configuration_step_id.id]
            res_id = record_step.record_id.res_id
            for subgroup in subgroups:
                if res_id not in subgroup:
                    subgroup[res_id] = record_step.id
                    break
            else:
                subgroups.append({res_id: record_step.id})
        result = []
        for subgroups in groups.values():
            for subgroup in subgroups:
                group = self.browse(list(subgroup.values()))
                if len(group) > 1:
                    result.append(group)
                else:
                    singles |= group
        return result, singles

    def _run_mail_group(self):
        """Run email steps of one email step on distinct documents, then
        render and queue their emails with one composer (R54).

        The group runs in one savepoint. If any of its steps fails, or the
        rendering fails, the whole group is rolled back and its steps run
        again one by one, each in its own savepoint, so that only the failing
        step is in error and keeps nothing (R50).

        :return: the children the steps created
        """
        children = self.browse()
        try:
            with self.env.cr.savepoint():
                deferred = self.with_context(
                    **{DEFER_MAIL_KEY: True, RUNNING_KEY: True}
                )
                for record_step in deferred:
                    # automation_oca's run: the steps are already locked, and
                    # the group's savepoint stands for theirs.
                    super(AutomationRecordStep, record_step).run(trigger_activity=False)
                if "error" in self.mapped("state"):
                    raise _GroupFailed()
                done = self.filtered(lambda r: r.state == "done")
                if done:
                    children = done._create_group_children()
                    done._queue_group_mails()
        except TransactionRollbackError:
            raise
        except Exception:
            _logger.info(
                "Automation steps: running %s email steps together failed, "
                "running them one by one",
                len(self),
                exc_info=True,
            )
            children = self.browse()
            for record_step in self:
                children |= record_step._run_locked(trigger_activity=False)
        return children.with_env(self.env)

    def _fill_childs(self, **kwargs):
        """In a group (R54), the children of the group's steps are created
        together afterwards (``_create_group_children``)."""
        if self.env.context.get(DEFER_MAIL_KEY) and not kwargs:
            return self.browse()
        return super()._fill_childs(**kwargs)

    def _create_group_children(self):
        """Create the children of done steps in one call, with the values
        automation_oca gives each child (R54)."""
        values = []
        for record_step in self:
            document = record_step.record_id.resource_ref
            for config_child in record_step.configuration_step_id.child_ids:
                values.append(
                    config_child._create_record_activity_vals(
                        document,
                        parent_id=record_step.id,
                        record_id=record_step.record_id.id,
                    )
                )
        return self.create(values)

    def _queue_group_mails(self):
        """Render and queue the emails of email steps of one email step, on
        distinct documents, with one mass-mail composer (R54). Each email and
        trace is linked to its own participant step."""
        config_step = self.configuration_step_id
        config_step.ensure_one()
        steps_by_res_id = {
            record_step.record_id.res_id: record_step.id for record_step in self
        }
        res_ids = list(steps_by_res_id)
        composer_values = {
            "model": self.record_id[:1].model,
            "composition_mode": "mass_mail",
            "template_id": config_step.mail_template_id.id,
        }
        if config_step.mail_author_id:
            composer_values["author_id"] = config_step.mail_author_id.id
            composer_values["email_from"] = config_step.mail_author_id.email_formatted
        context = {
            "active_ids": res_ids,
            STEPS_BY_RES_ID_KEY: tuple(steps_by_res_id.items()),
        }
        composer = (
            self.env["mail.compose.message"]
            .with_context(**context)
            .create(composer_values)
        )
        composer = composer.with_context(**context, **self[:1]._run_mail_context())
        composer._action_send_mail()

    # Helpers

    def _prefetch_documents(self):
        """Read the participants' documents in one query per model. Each
        step reads its own document (automation_oca's filter check), which
        would otherwise cost one query per step."""
        res_ids_by_model = defaultdict(set)
        for record in self.record_id:
            if record.model in self.env and record.res_id:
                res_ids_by_model[record.model].add(record.res_id)
        for model, res_ids in res_ids_by_model.items():
            self.env[model].browse(res_ids).exists().fetch()

    @api.model
    def _get_step_batch_size(self):
        """R51: a positive integer, 100 when missing or invalid."""
        value = self.env["ir.config_parameter"].sudo().get_param(BATCH_SIZE_PARAM, "")
        try:
            size = int(value)
        except (TypeError, ValueError):
            return DEFAULT_BATCH_SIZE
        return size if size > 0 else DEFAULT_BATCH_SIZE

    @api.model
    def _get_step_time_budget(self):
        """R52: seconds; 0 means no budget; 50 when missing or invalid."""
        value = self.env["ir.config_parameter"].sudo().get_param(TIME_BUDGET_PARAM, "")
        try:
            budget = float(value)
        except (TypeError, ValueError):
            return DEFAULT_TIME_BUDGET
        if budget < 0 or math.isnan(budget) or math.isinf(budget):
            return DEFAULT_TIME_BUDGET
        return budget

    @api.model
    def _trigger_step_job(self):
        """R52, R53: due steps remain; the next poll continues."""
        self.env.ref(STEP_JOB_CRON).sudo()._trigger()

    @api.model
    def _note_queued_mails(self, count):
        """Count the emails this transaction queued (R48)."""
        data = self.env.cr.postcommit.data
        data[QUEUED_KEY] = data.get(QUEUED_KEY, 0) + count

    @api.model
    def _pop_queued_mails(self):
        return self.env.cr.postcommit.data.pop(QUEUED_KEY, 0)

    @api.model
    def _wake_mail_queue(self):
        """R48: trigger the mail queue job for now, once per transaction."""
        data = self.env.cr.postcommit.data
        Trigger = self.env["ir.cron.trigger"].sudo()
        if Trigger.browse(data.get(WAKE_KEY, [])).exists():
            return
        cron = self.env.ref(MAIL_QUEUE_CRON, raise_if_not_found=False)
        if cron:
            data[WAKE_KEY] = cron.sudo()._trigger().ids
