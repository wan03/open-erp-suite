# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R24, R90 of specs/l10n_do_payroll_statutory_pay.md: on the page "Dominican
payroll settings", which only payroll managers open, the company's default of
"pay one twelfth without the cap" for new Christmas runs."""

from odoo import api, fields, models


class PayrollSetup(models.TransientModel):
    _inherit = "l10n_do.payroll.setup"

    christmas_uncapped = fields.Boolean(
        string="Christmas salary: pay one twelfth without the cap",
        help="The default of new Christmas runs: when the cap of five minimum "
        "wages applies, pay the rest of one twelfth of the year's ordinary "
        "salary as additional Christmas salary.",
    )

    @api.model
    def action_open(self):
        action = super().action_open()
        setup = self.browse(action["res_id"])
        setup.christmas_uncapped = setup.company_id.sudo().l10n_do_christmas_uncapped
        return action

    def action_apply(self):
        self.ensure_one()
        self._check_manager()
        self.company_id.sudo().l10n_do_christmas_uncapped = self.christmas_uncapped
        return super().action_apply()
