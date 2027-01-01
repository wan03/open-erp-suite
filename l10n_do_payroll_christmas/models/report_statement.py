# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R27 of specs/l10n_do_payroll_statutory_pay.md: the "Constancia de salario
de Navidad", the written statement of the Christmas salary owed to an
employee who leaves (CT art. 221), computed as R21 up to the end of the
contract, without projection."""

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.statutory import format_amount


class ReportChristmasStatement(models.AbstractModel):
    _name = "report.l10n_do_payroll_christmas.report_constancia_navidad"
    _description = "Christmas salary statement"

    @api.model
    def _get_report_values(self, docids, data=None):
        """``data`` may give ``date_to``, the end of the contract (T); by
        default it is the end of the employee's last contract."""
        data = data or {}
        employees = self.env["hr.employee"].browse(docids)
        given = fields.Date.to_date(data.get("date_to")) if data.get("date_to") else None
        statements = []
        for employee in employees:
            end = given
            if not end:
                versions = employee.sudo()._l10n_do_contract_versions()
                end = versions and employee.sudo().l10n_do_employment_end(
                    versions[-1].date_start
                )
            if not end:
                raise UserError(
                    self.env._(
                        "%(employee)s has no end of contract: the statement is for "
                        "an employee who leaves.",
                        employee=employee.name,
                    )
                )
            salary = employee.l10n_do_christmas_salary(end.year, date_to=end)
            statements.append(
                {
                    "employee": employee,
                    "company": employee.company_id,
                    "year": salary.year,
                    "date_from": salary.date_from.strftime("%d/%m/%Y"),
                    "date_to": salary.date_to.strftime("%d/%m/%Y"),
                    "ordinary": format_amount(salary.ordinary_salary),
                    "twelfth": format_amount(salary.twelfth),
                    "cap": format_amount(salary.cap) if salary.capped else False,
                    "amount": format_amount(salary.amount),
                }
            )
        return {
            "doc_ids": docids,
            "doc_model": "hr.employee",
            "docs": employees,
            "statements": statements,
        }
