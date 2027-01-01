# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models


class AccountPartialReconcile(models.Model):
    _inherit = "account.partial.reconcile"

    def _payroll_payslips(self):
        lines = (self.debit_move_id | self.credit_move_id).sudo()
        return lines.payroll_payslip_id

    @api.model_create_multi
    def create(self, vals_list):
        partials = super().create(vals_list)
        # Question 8 of issue #330, answered in #342: as built, R19 is also
        # checked on manual matches.
        if not self.env.context.get("payroll_reconcile_checked"):
            # R19: a reconciliation made by hand (a payment registered from the
            # journal items, a manual match) must not lower the residual of a
            # net-pay item below what live orders include plus what is held.
            # This module's own steps check the invariant themselves.
            items = (partials.debit_move_id | partials.credit_move_id).sudo()
            items = items.filtered("payroll_payslip_id")
            items._payroll_lock()
            items._payroll_check_commitment()
        partials._payroll_payslips()._payroll_refresh_paid()
        return partials

    def unlink(self):
        slips = self._payroll_payslips()
        res = super().unlink()
        slips._payroll_refresh_paid()
        return res
