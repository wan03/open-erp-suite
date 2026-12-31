# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class RentalReturnWizard(models.TransientModel):
    _inherit = "rental.return.wizard"

    # R77
    late_fee_waive = fields.Boolean(string="Do not charge lateness on this return")
    late_fee_waive_reason = fields.Text(string="Reason for not charging lateness")

    def action_confirm(self):
        """R77: a manager may not charge the lateness of this return; the
        late-fee charges are then created waived, with the reason."""
        self.ensure_one()
        if not self.late_fee_waive:
            return super().action_confirm()
        self.env["rental.charge"]._rental_check_manager()
        reason = (self.late_fee_waive_reason or "").strip()
        if len(reason) < 10:
            raise UserError(self.env._("The reason must have at least 10 characters."))
        return super(
            RentalReturnWizard, self.with_context(rental_late_fee_waive_reason=reason)
        ).action_confirm()


class RentalReturnWizardLine(models.TransientModel):
    _inherit = "rental.return.wizard.line"

    # R67
    late_fee_policy = fields.Char(
        string="Late-fee policy", compute="_compute_late_fee_policy"
    )

    @api.depends("rental_id")
    def _compute_late_fee_policy(self):
        for line in self:
            rental = line.rental_id
            if rental and rental.late_fee_policy_id:
                line.late_fee_policy = (
                    f"{rental.late_fee_policy_id.sudo().name} "
                    f"({rental.late_fee_policy_origin})"
                )
            else:
                line.late_fee_policy = False
