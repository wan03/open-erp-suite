# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of the reports' acceptance tests (specs/l10n_do_payroll_filings.md,
"Reports"): those of the TSS files. Every person, company and number here is
made up."""

import io

import openpyxl

from odoo.addons.l10n_do_payroll_tss.tests.common import D, TssCase

__all__ = ["D", "ReportCase"]


class ReportCase(TssCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll_reports"], ["es_DO"], overwrite=True
        )
        cls.Report = cls.env["l10n_do.payroll.report"]

    def report(self, report_type, user=None, **values):
        """A report of the fixtures' company, in Spanish, run by ``user``."""
        Report = self.Report.with_user(user) if user else self.Report
        return Report.with_context(lang="es_DO").create(
            dict({"report_type": report_type, "company_id": self.company.id}, **values)
        )

    def table(self, report, index=0):
        return report._l10n_do_tables()[index]

    def column(self, table, label):
        """The values of the column with this Spanish label, and its total."""
        return table.column(label)

    @staticmethod
    def xlsx_rows(content):
        sheet = openpyxl.load_workbook(io.BytesIO(content)).active
        return [list(row) for row in sheet.iter_rows(values_only=True)]

    def march_run(self):
        """H3 test 37's run "Nómina marzo 2026" of Ana and Bruno, confirmed."""
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3, compute=False)
        bruno = self.payslip(self.bruno, 2026, 3, compute=False)
        (ana | bruno).payslip_run_id = run
        run.action_l10n_do_confirm()
        self.assertEqual((ana.state, bruno.state), ("done", "done"))
        return run
