# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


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
