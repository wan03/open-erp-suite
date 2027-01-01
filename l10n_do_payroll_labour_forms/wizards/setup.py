# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81: the company's vacation leave types, on the payroll's setup page."""

from odoo import api, fields, models


class PayrollSetup(models.TransientModel):
    _inherit = "l10n_do.payroll.setup"

    dgt_vacation_leave_type_ids = fields.Many2many(
        "hr.leave.type",
        string="Vacation leave types",
        help="The validated time off of these types gives the vacation dates of "
        "the Ministry of Labour's lists.",
    )

    @api.model
    def action_open(self):
        action = super().action_open()
        setup = self.browse(action["res_id"])
        setup.dgt_vacation_leave_type_ids = (
            setup.company_id.sudo().l10n_do_dgt_vacation_leave_type_ids
        )
        return action

    def action_apply(self):
        self.ensure_one()
        self._check_manager()
        self.company_id.sudo().l10n_do_dgt_vacation_leave_type_ids = (
            self.dgt_vacation_leave_type_ids
        )
        return super().action_apply()
