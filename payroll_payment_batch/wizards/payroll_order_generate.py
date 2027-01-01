# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class PayrollOrderGenerate(models.TransientModel):
    """R25: before a payroll order's file is generated again, the earlier files
    of the order are shown."""

    _name = "payroll.order.generate"
    _description = "Generate a payroll order's file again"

    order_id = fields.Many2one(
        "account.payment.order", required=True, readonly=True, ondelete="cascade"
    )
    file_ids = fields.Many2many(
        "payroll.payment.file",
        string="Files generated before",
        compute="_compute_file_ids",
    )

    @api.depends("order_id")
    def _compute_file_ids(self):
        for wizard in self:
            wizard.file_ids = wizard.order_id.payroll_file_ids

    def action_confirm(self):
        self.ensure_one()
        return self.order_id.open2generated() or {"type": "ir.actions.act_window_close"}
