# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81: what the work certificate shows, and only that (CT art. 70)."""

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, formatLang


class ReportCertificadoTrabajo(models.AbstractModel):
    _name = "report.l10n_do_payroll_termination.certificado_trabajo"
    _description = "Work certificate"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env["l10n_do.payroll.termination"].browse(docids)
        docs.check_access("read")
        certificates = {}
        for termination in docs:
            if termination.state == "borrador":
                raise UserError(
                    self.env._(
                        "The work certificate is issued once the termination is "
                        "confirmed."
                    )
                )
            employee = termination.employee_id
            version = employee.l10n_do_version_on(termination.date_end)
            # Issue #345, question 5 (as built; cédula or date of issue).
            certificates[termination.id] = {
                "entry": format_date(
                    self.env, version.l10n_do_service_start(), date_format="dd/MM/yyyy"
                ),
                "exit": format_date(
                    self.env, termination.date_end, date_format="dd/MM/yyyy"
                ),
                "work": version.job_title or version.job_id.name or "",
                "salary": formatLang(self.env, version.wage, digits=2),
                "currency": version.currency_id.symbol or "",
            }
        return {
            "doc_ids": docs.ids,
            "doc_model": "l10n_do.payroll.termination",
            "docs": docs,
            "certificates": certificates,
        }
