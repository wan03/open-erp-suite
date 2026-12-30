# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, fields, models


class AutomationRecordStep(models.Model):
    _inherit = "automation.record.step"

    ab_variant_id = fields.Many2one(
        "automation.step.variant",
        string="A/B Version",
        index=True,
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    ab_held = fields.Boolean(
        string="Held for the A/B Test",
        index=True,
        readonly=True,
        copy=False,
    )

    # ------------------------------------------------------------
    # Assignment (R42, R43, R45)
    # ------------------------------------------------------------

    def _ab_assign(self):
        """Give the participant step its variant, or hold it, when it first
        comes to run (R43). This runs inside the step's savepoint (R3): if
        the step fails, its assignment is rolled back with it.

        :return: the variant to send, or an empty recordset if the step has
          no A/B test or is held
        """
        self.ensure_one()
        Variant = self.env["automation.step.variant"]
        step = self.configuration_step_id.sudo()
        if not step.ab_enabled:
            return Variant
        if self.is_test:
            # R43: test participants get A and are not counted.
            variant = step.ab_variant_ids.filtered(lambda v: v.code == "A")
            self.sudo().ab_variant_id = variant
            return variant
        if self.ab_variant_id and not self.ab_held:
            # A retry sends the same variant again.
            return self.ab_variant_id
        step._ab_lock()
        step.invalidate_recordset()
        step.ab_variant_ids.invalidate_recordset()
        step._ab_decide_if_due()
        if step.ab_winner_id:
            self.sudo().write({"ab_variant_id": step.ab_winner_id.id, "ab_held": False})
            return step.ab_winner_id
        if self.ab_held:
            # Run before the decision (the run button, or the event that
            # activated it happening again): it stays held, with its date.
            self._ab_hold()
            return Variant
        variant = step._ab_next_group()
        if variant:
            self.sudo().ab_variant_id = variant
            return variant
        self._ab_hold()
        return Variant

    def _ab_hold(self):
        """R45: a held step sends nothing and stays scheduled: at the
        decision time, or with no date in manual mode."""
        step = self.configuration_step_id.sudo()
        date = step._ab_held_date()
        self.sudo().write({"ab_held": True, "scheduled_date": date})
        step._ab_trigger_step_job(date)

    def _ab_is_held(self):
        return self.ab_held and self.state == "scheduled"

    def write(self, vals):
        """R45: a held step is not done. automation_oca marks a step done
        once its run method returns; a held step keeps its state."""
        if vals.get("state") == "done":
            held = self.filtered(lambda s: s._ab_is_held())
            if held:
                others = self - held
                kept = {
                    key: value
                    for key, value in vals.items()
                    if key not in ("state", "processed_on")
                }
                if kept:
                    super(AutomationRecordStep, held).write(kept)
                if others:
                    super(AutomationRecordStep, others).write(vals)
                return True
        return super().write(vals)

    def _run_mail(self):
        """R44: an email step sends its variant's template on its variant's
        step mailing (see ``mail.compose.message``); a held step sends
        nothing (R45)."""
        self._ab_assign()
        if self._ab_is_held():
            return False
        return super()._run_mail()

    def _run_sms(self):
        """R44: an SMS step sends its variant's template on its variant's
        step mailing; a held step sends nothing (R45)."""
        self._ab_assign()
        if self._ab_is_held():
            return False
        return super()._run_sms()

    def _prepare_sms_composer_values(self):
        values = super()._prepare_sms_composer_values()
        variant = self.ab_variant_id
        if variant and variant.code != "A":
            variant = variant.sudo()
            values.update(
                template_id=variant.sms_template_id.id,
                body=variant.sms_template_id.body,
                mailing_id=variant.mailing_id.id,
            )
        return values

    def _queue_group_mails(self):
        """R44: grouped rendering (phase 1 R54) by step and variant: two
        variants never share a composer."""
        by_variant = defaultdict(lambda: self.browse())
        for record_step in self:
            by_variant[record_step.ab_variant_id] |= record_step
        if len(by_variant) <= 1:
            return super()._queue_group_mails()
        for variant in sorted(by_variant, key=lambda v: v.sequence):
            super(AutomationRecordStep, by_variant[variant])._queue_group_mails()

    @api.model
    def _cron_automation_steps(self):
        """R46: decide the automatic tests whose decision time has passed,
        then run the due steps (the held ones with the winner)."""
        self.env["automation.configuration.step"]._ab_decide_due()
        return super()._cron_automation_steps()

    def _get_step_actions(self):
        """R45: the participant form says a step is held for the A/B test."""
        actions = super()._get_step_actions()
        if self.ab_variant_id:
            actions = [
                *actions,
                {
                    "icon": "fa fa-flask",
                    "name": self.env._("Version %s", self.ab_variant_id.code),
                    "done": True,
                    "color": "text-info",
                },
            ]
        if self.ab_held and self.state == "scheduled":
            actions = [
                *actions,
                {
                    "icon": "fa fa-pause",
                    "name": self.env._("Held for the A/B test"),
                    "done": True,
                    "color": "text-warning",
                },
            ]
        return actions

    @api.depends("state", "ab_held", "ab_variant_id")
    def _compute_step_actions(self):
        return super()._compute_step_actions()
