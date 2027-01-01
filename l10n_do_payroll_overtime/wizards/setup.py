# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The company's shift gap on the page "Dominican payroll settings" (R39, R44
of specs/l10n_do_payroll_statutory_pay.md)."""

from odoo import api, fields, models


class PayrollSetup(models.TransientModel):
    _inherit = "l10n_do.payroll.setup"

    shift_gap_hours = fields.Float(
        string="Longest break within a shift (hours)",
        digits=(16, 2),
        help="Two worked intervals of the same day separated by less than this "
        "are one shift for the night increase. This is the company's own rule, "
        "not a number of the law.",
    )

    @api.model
    def action_open(self):
        action = super().action_open()
        setup = self.browse(action["res_id"])
        setup.shift_gap_hours = setup.company_id.l10n_do_shift_gap_hours
        return action

    def action_apply(self):
        self.ensure_one()
        self._check_manager()
        self.company_id.sudo().l10n_do_shift_gap_hours = self.shift_gap_hours
        return super().action_apply()
