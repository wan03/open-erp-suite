# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class SmsComposer(models.TransientModel):
    _inherit = "sms.composer"

    automation_record_step_id = fields.Many2one("automation.record.step")

    def _prepare_mass_sms_trace_values(self, record, sms_values):
        trace_values = super()._prepare_mass_sms_trace_values(record, sms_values)
        if self.automation_record_step_id:
            trace_values["automation_record_step_id"] = (
                self.automation_record_step_id.id
            )
        return trace_values
