# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R61: "Plan anual de vacaciones": for a year, each employee's name, cédula,
position and planned vacations (Reg. art. 30), printed or as a spreadsheet,
for the posting and filing of CT arts. 186-187, which the user does."""

import base64
import io
from datetime import date

import xlsxwriter

from odoo import api, fields, models

ACTIVE_STATES = ("confirm", "validate1", "validate")


class PayrollVacationPlan(models.TransientModel):
    _name = "l10n_do.payroll.vacation.plan"
    _description = "Yearly vacation plan"

    year = fields.Integer(
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    file_data = fields.Binary(string="Spreadsheet", readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    @api.model
    def _l10n_do_employees(self, company, year):
        """The employees of ``company`` with a version of a contract in force
        during ``year``."""
        start, end = date(year, 1, 1), date(year, 12, 31)
        employees = (
            self.env["hr.employee"]
            .sudo()
            .search([("company_id", "=", company.id)], order="name, id")
        )
        return employees.filtered(lambda e: e.l10n_do_employed_days(start, end))

    def _l10n_do_rows(self):
        """One row per employee: name, cédula, position and the vacations
        planned in the year (approved or requested)."""
        self.ensure_one()
        start, end = date(self.year, 1, 1), date(self.year, 12, 31)
        Leave = self.env["hr.leave"].sudo()
        rows = []
        for employee in self._l10n_do_employees(self.company_id, self.year):
            leaves = Leave.search(
                [
                    ("employee_id", "=", employee.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "in", ACTIVE_STATES),
                    ("request_date_from", "<=", end),
                    ("request_date_to", ">=", start),
                ],
                order="request_date_from, id",
            )
            rows.append(
                {
                    "employee": employee.name,
                    "cedula": employee.identification_id or employee.passport_id or "",
                    "position": employee.job_title or employee.job_id.name or "",
                    "periods": [leave._l10n_do_period_label() for leave in leaves],
                }
            )
        return rows

    def action_print(self):
        self.ensure_one()
        return self.env.ref(
            "l10n_do_payroll_vacation.action_report_vacation_plan"
        ).report_action(self)

    def _l10n_do_xlsx(self):
        """The plan as a spreadsheet (XLSX)."""
        self.ensure_one()
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {"in_memory": True})
        sheet = book.add_worksheet(str(self.year))
        bold = book.add_format({"bold": True})
        sheet.write(
            0, 0, self.env._("Yearly vacation plan %(year)s", year=self.year), bold
        )
        sheet.write(1, 0, self.company_id.name)
        headers = [
            self.env._("Employee"),
            self.env._("Cédula"),
            self.env._("Position"),
            self.env._("Planned vacations"),
        ]
        for column, header in enumerate(headers):
            sheet.write(3, column, header, bold)
        for index, row in enumerate(self._l10n_do_rows(), start=4):
            sheet.write(index, 0, row["employee"])
            sheet.write(index, 1, row["cedula"])
            sheet.write(index, 2, row["position"])
            sheet.write(index, 3, "; ".join(row["periods"]))
        sheet.set_column(0, 0, 32)
        sheet.set_column(1, 2, 18)
        sheet.set_column(3, 3, 60)
        book.close()
        return output.getvalue()

    def action_export(self):
        self.ensure_one()
        self.write(
            {
                "file_data": base64.b64encode(self._l10n_do_xlsx()),
                "file_name": self.env._("vacation_plan_%(year)s.xlsx", year=self.year),
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/file_data/"
            f"{self.file_name}?download=true",
            "target": "self",
        }
