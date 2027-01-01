# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class RentalChargeWaiveWizard(models.TransientModel):
    """R24: waive or reduce a charge."""

    _name = "rental.charge.waive.wizard"
    _description = "Waive a rental charge"

    charge_id = fields.Many2one("rental.charge", required=True, ondelete="cascade")
    currency_id = fields.Many2one(related="charge_id.currency_id")
    current_amount = fields.Monetary(related="charge_id.amount")
    mode = fields.Selection(
        [("full", "Full waiver"), ("reduce", "Reduction")],
        required=True,
        default="full",
    )
    new_amount = fields.Monetary(string="New amount")
    category = fields.Selection(
        [
            ("extension", "Extension agreed"),
            ("goodwill", "Commercial gesture"),
            ("our_fault", "Our error or responsibility"),
            ("other", "Other"),
        ],
        string="Reason category",
        required=True,
    )
    reason = fields.Text(required=True, help="At least 10 characters.")

    def action_apply(self):
        self.ensure_one()
        self.charge_id._rental_waive(
            self.mode, self.category, self.reason, new_amount=self.new_amount
        )
        return {"type": "ir.actions.act_window_close"}
