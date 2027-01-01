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
        partials._payroll_payslips()._payroll_refresh_paid()
        return partials

    def unlink(self):
        slips = self._payroll_payslips()
        res = super().unlink()
        slips._payroll_refresh_paid()
        return res
