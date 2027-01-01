# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from ..models.common import DP1


class PayrollPayBank(models.TransientModel):
    _inherit = "payroll.pay.bank"

    def _payroll_check_before(self, slips):
        """R46: paying Dominican payslips by bank needs an answer to DP1 in
        force on the execution date; without one, l10n_do_payroll's D-E4."""
        res = super()._payroll_check_before(slips)
        if any(slip._l10n_do_payroll_payment_applies() for slip in slips):
            self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                DP1, self.date, self.company_id
            )
        return res
