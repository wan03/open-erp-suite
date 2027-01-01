# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class PayrollHoldResolve(models.TransientModel):
    """R24: the reason asked when a payroll manager resolves held amounts."""

    _name = "payroll.hold.resolve"
    _description = "Resolve held salary payments"

    hold_ids = fields.Many2many("payroll.payment.hold", string="Held amounts")
    resolution = fields.Selection(
        [("release", "Release"), ("paid", "Confirm paid")], required=True
    )
    reason = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        if self.resolution == "release":
            self.hold_ids.action_release(self.reason)
        else:
            self.hold_ids.action_confirm_paid(self.reason)
        return {"type": "ir.actions.act_window_close"}
