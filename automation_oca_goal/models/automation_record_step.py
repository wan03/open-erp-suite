# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import traceback
from collections import defaultdict

from psycopg2.extensions import TransactionRollbackError

from odoo import fields, models

_logger = logging.getLogger(__name__)

# Context key: ids of participant steps whose goal the step job already
# checked in their batch (R14), so that they are not checked again one by one.
GOAL_CHECKED_KEY = "automation_goal_checked_step_ids"


class AutomationRecordStep(models.Model):
    _inherit = "automation.record.step"

    def _goal_steps_to_check(self):
        """Scheduled steps of real participants of automations with a goal."""
        return self.filtered(
            lambda step: step.state == "scheduled"
            and not step.is_test
            and step.configuration_id.goal_kind != "none"
        )

    def _goal_check_before_run(self):
        """R14: look for hits of the steps' participants before the steps run,
        once per automation, and cancel the steps of participants that have
        reached the goal. A check that fails puts its steps in error, with
        nothing of the check kept (R3, as phase 1 R50)."""
        by_configuration = defaultdict(lambda: self.browse())
        for step in self._goal_steps_to_check():
            by_configuration[step.configuration_id] |= step
        for configuration, steps in by_configuration.items():
            try:
                with self.env.cr.savepoint():
                    configuration._goal_check_before_run(steps)
            except TransactionRollbackError:
                raise
            except Exception:
                _logger.info(
                    "Automation %s: checking the goal before %s steps failed",
                    configuration.id,
                    len(steps),
                    exc_info=True,
                )
                steps.sudo().write(
                    {
                        "state": "error",
                        "error_trace": traceback.format_exc(),
                        "processed_on": fields.Datetime.now(),
                    }
                )

    def _run_batch_steps(self):
        """The step job (phase 1 R51): check the goals of the batch's
        participants once per automation, then run the steps left."""
        self._goal_check_before_run()
        remaining = self.filtered(lambda step: step.state == "scheduled")
        checked = remaining.with_context(**{GOAL_CHECKED_KEY: tuple(remaining.ids)})
        children = super(AutomationRecordStep, checked)._run_batch_steps()
        return children.with_env(self.env)

    def _run_locked(self, trigger_activity=True):
        """Any other way a step runs (the run button, a step run at once, a
        child activated by an event): check the participant's goal first
        (R14).

        The check runs in its own savepoint just before phase 1's savepoint
        of the step, in the same transaction and batch (R3). TODO(issue #201,
        question 2): confirm this is acceptable."""
        self.ensure_one()
        if self.id not in self.env.context.get(GOAL_CHECKED_KEY, ()):
            if self._goal_steps_to_check():
                self._goal_check_before_run()
                if self.state != "scheduled":
                    return self.browse()
        return super()._run_locked(trigger_activity=trigger_activity)
