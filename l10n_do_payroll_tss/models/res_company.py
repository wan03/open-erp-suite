# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R2 of specs/l10n_do_payroll_filings.md: filings are made only for Dominican
companies in DOP."""

from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_do_payroll_check_filing_company(self):
        """R2: refuse a filing for a company outside the Dominican Republic or
        not in DOP, with the payroll's own message (D-E1)."""
        Payslip = self.env["hr.payslip"]
        for company in self:
            Payslip.new({"company_id": company.id})._l10n_do_check_company()
