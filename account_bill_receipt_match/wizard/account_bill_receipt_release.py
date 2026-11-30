# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AccountBillReceiptRelease(models.TransientModel):
    _name = "account.bill.receipt.release"
    _description = "Release a receipt hold on a vendor bill"

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Bill",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    reason = fields.Text(
        required=True,
        help="Why this bill may be paid although it charges more than was "
        "received. Kept on the bill and posted in its chatter.",
    )

    def action_confirm(self):
        """R15: release the hold with the reason given."""
        self.ensure_one()
        self.move_id._receipt_release(self.reason)
        return {"type": "ir.actions.act_window_close"}
