# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class RentalReturnWizard(models.TransientModel):
    _inherit = "rental.return.wizard"

    # R77
    late_fee_waive = fields.Boolean(string="Do not charge lateness on this return")
    late_fee_waive_reason = fields.Text(string="Reason for not charging lateness")


class RentalReturnWizardLine(models.TransientModel):
    _inherit = "rental.return.wizard.line"

    # R67
    late_fee_policy = fields.Char(
        string="Late-fee policy", compute="_compute_late_fee_policy"
    )

    @api.depends("rental_id")
    def _compute_late_fee_policy(self):
        for line in self:
            line.late_fee_policy = False
