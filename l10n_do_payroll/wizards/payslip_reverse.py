# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
""" "Reverse" (R79): OCA's refund of a confirmed payslip, with its reason."""

from odoo import api, fields, models


class PayslipReverse(models.TransientModel):
    _name = "l10n_do.payroll.payslip.reverse"
    _description = "Reverse a payslip"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, readonly=True, ondelete="cascade"
    )
    reason = fields.Text(required=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        context = self.env.context
        if context.get("active_model") == "hr.payslip" and context.get("active_id"):
            values.setdefault("payslip_id", context["active_id"])
        return values

    def action_reverse(self):
        self.ensure_one()
        self.payslip_id.with_context(l10n_do_reversal_reason=self.reason).refund_sheet()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": self.payslip_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
