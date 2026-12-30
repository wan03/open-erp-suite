# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from .automation_configuration_step import SKIP_WINDOW_KEY

# Context key: ids of participant steps a person asked to run with the run
# button; they run outside the window (R62, Q11).
FORCE_RUN_KEY = "automation_send_time_force_ids"


class AutomationRecordStep(models.Model):
    _inherit = "automation.record.step"

    send_time_moved = fields.Boolean(
        string="Moved to the sending window",
        readonly=True,
        copy=False,
        help="The step's date was moved so that it runs within its sending window.",
    )

    # ------------------------------------------------------------
    # Activation by an event (R61)
    # ------------------------------------------------------------

    def _activate(self):
        """R61: a waiting step of a step with a window, activated by an event,
        gets the window's date. automation_oca's rule then applies: it runs at
        once when that date is past, otherwise it gets a cron trigger."""
        windowed = self.filtered(
            lambda r: not r.scheduled_date
            and r.configuration_step_id
            and r.configuration_step_id._send_time_has_window()
        )
        now = fields.Datetime.now()
        for record_step in windowed:
            config = record_step.configuration_step_id
            document = record_step.record_id.resource_ref
            date = config.with_context(
                **{SKIP_WINDOW_KEY: True}
            )._get_record_activity_scheduled_date(document, force=True)
            moved = config._send_time_adjust(document, date)
            record_step.write(
                {
                    "scheduled_date": moved,
                    "do_not_wait": moved < now,
                    "send_time_moved": moved != date,
                }
            )
        result = super(AutomationRecordStep, self - windowed)._activate()
        windowed._trigger_activities()
        return result

    # ------------------------------------------------------------
    # Check at run time (R62)
    # ------------------------------------------------------------

    def _send_time_defer(self):
        """R62: participant steps of steps with a window that are due outside
        their window are not run: their date moves to the window's next start
        from now, with a cron trigger.

        :return: the participant steps that were moved
        """
        forced = set(self.env.context.get(FORCE_RUN_KEY) or ())
        now = fields.Datetime.now()
        moved_steps = self.browse()
        for record_step in self:
            config = record_step.configuration_step_id
            if (
                record_step.id in forced
                or record_step.state != "scheduled"
                or not record_step.scheduled_date
                or not config
                or not config._send_time_has_window()
            ):
                continue
            document = record_step.record_id.resource_ref
            if document is None:
                # automation_oca rejects it when it runs.
                continue
            moved = config._send_time_window_date(document, now)
            if moved == now:
                continue
            record_step.write(
                {
                    "scheduled_date": moved,
                    "do_not_wait": False,
                    "send_time_moved": True,
                }
            )
            moved_steps |= record_step
        moved_steps._trigger_activities()
        return moved_steps

    def _run_locked(self, trigger_activity=True):
        """R62: a step run at once, activated by an event or run by the step
        job is checked against its window first."""
        if self._send_time_defer():
            return self.browse()
        return super()._run_locked(trigger_activity=trigger_activity)

    def _run_batch_steps(self):
        """R62: the step job leaves the steps outside their window, before
        phase 1 groups the email steps (R54)."""
        moved_steps = self._send_time_defer()
        return super(AutomationRecordStep, self - moved_steps)._run_batch_steps()

    def action_run(self):
        """R62, Q11: the run button runs the step even outside its window: a
        person asked for it."""
        return super(
            AutomationRecordStep, self.with_context(**{FORCE_RUN_KEY: tuple(self.ids)})
        ).action_run()

    # ------------------------------------------------------------
    # Participant form (R64)
    # ------------------------------------------------------------

    @api.depends("state", "send_time_moved")
    def _compute_step_actions(self):
        return super()._compute_step_actions()

    def _get_step_actions(self):
        actions = super()._get_step_actions()
        if self.send_time_moved:
            actions = list(actions) + [
                {
                    "icon": "fa fa-clock-o",
                    "name": self.env._("Moved to the sending window"),
                    "done": True,
                    "color": "text-info",
                }
            ]
        return actions
