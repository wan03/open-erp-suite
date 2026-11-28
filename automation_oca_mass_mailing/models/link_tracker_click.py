# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class LinkTrackerClick(models.Model):
    _inherit = "link.tracker.click"

    @api.model
    def add_click(self, code, automation_record_step_id=False, **route_values):
        """Link the clicks recorded by automation_oca's redirect to the email
        trace of the participant step (R32). Community's click values then
        carry the trace and its mailing; the campaign comes from the link."""
        if automation_record_step_id and not route_values.get("mailing_trace_id"):
            record_step = (
                self.env["automation.record.step"]
                .sudo()
                .browse(automation_record_step_id)
                .exists()
            )
            trace = record_step._get_last_trace("mail")
            if trace:
                route_values["mailing_trace_id"] = trace.id
        return super().add_click(
            code, automation_record_step_id=automation_record_step_id, **route_values
        )
