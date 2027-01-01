# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The company's side of the TSS files (R2, R15, R18 of
specs/l10n_do_payroll_filings.md)."""

from odoo import fields, models

ENCODINGS = [
    ("windows-1252", "Windows-1252"),
    ("iso-8859-1", "ISO-8859-1"),
    ("ascii", "ASCII, accented letters without their accent"),
]
LINE_END_CHOICES = [("crlf", "CRLF (Windows)"), ("lf", "LF")]
# R15: the payroll every Dominican company has in SUIR from the start. It is
# the name of a record of the company's data, kept as SUIR shows it.
MAIN_PAYROLL_KEY = "001"
MAIN_PAYROLL_NAME = "Nómina principal"


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_tss_encoding = fields.Selection(
        ENCODINGS,
        string="Encoding",
        default="windows-1252",
        required=True,
        help="How the letters of the TSS files are written. TSS's own Excel "
        "templates write Windows-1252.",
    )
    l10n_do_tss_line_end = fields.Selection(
        LINE_END_CHOICES,
        string="Line end",
        default="crlf",
        required=True,
        help="What ends each record of the TSS files, the last one included.",
    )
    l10n_do_tss_payroll_id = fields.Many2one(
        "l10n_do.payroll.tss.payroll",
        string="Default TSS payroll",
        help="The TSS payroll of the versions that do not name one.",
    )

    def _l10n_do_payroll_check_filing_company(self):
        """R2: refuse a filing for a company outside the Dominican Republic or
        not in DOP, with the payroll's own message (D-E1)."""
        Payslip = self.env["hr.payslip"]
        for company in self:
            Payslip.new({"company_id": company.id})._l10n_do_check_company()

    def _l10n_do_tss_default_payroll(self):
        """R15: the company's default TSS payroll; ``001`` "Nómina principal" is
        created when the company has none."""
        self.ensure_one()
        company = self.sudo()
        if company.l10n_do_tss_payroll_id:
            return company.l10n_do_tss_payroll_id
        Payroll = self.env["l10n_do.payroll.tss.payroll"].sudo()
        payroll = Payroll.search(
            [("company_id", "=", company.id), ("key", "=", MAIN_PAYROLL_KEY)], limit=1
        ) or Payroll.create(
            {
                "company_id": company.id,
                "key": MAIN_PAYROLL_KEY,
                "name": MAIN_PAYROLL_NAME,
            }
        )
        company.l10n_do_tss_payroll_id = payroll
        return payroll
