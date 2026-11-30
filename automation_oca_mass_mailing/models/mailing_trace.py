# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class MailingTrace(models.Model):
    _inherit = "mailing.trace"

    automation_record_step_id = fields.Many2one(
        "automation.record.step",
        string="Participant Step",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
    )

    def write(self, vals):
        """Pass SMS clicks and bounces on to the participant step (R24, R25).

        Community's delivery reports write the status directly instead of going
        through ``set_bounced``, so the hook is on ``write``."""
        clicked = bool(vals.get("links_click_datetime"))
        bounced = vals.get("trace_status") == "bounce"
        if not (clicked or bounced):
            return super().write(vals)
        sms_traces = self.filtered(
            lambda t: t.trace_type == "sms" and t.automation_record_step_id
        )
        first_clicks = (
            sms_traces.filtered(lambda t: not t.links_click_datetime)
            if clicked
            else self.browse()
        )
        new_bounces = (
            sms_traces.filtered(lambda t: t.trace_status != "bounce")
            if bounced
            else self.browse()
        )
        result = super().write(vals)
        if first_clicks:
            first_clicks.automation_record_step_id.sudo()._set_sms_clicked()
        if new_bounces:
            new_bounces.automation_record_step_id.sudo()._set_sms_bounced()
        return result
