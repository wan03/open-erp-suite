# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The DGT-2 list (R48 of specs/l10n_do_payroll_statutory_pay.md): for a month,
each employee with cédula, position and overtime hours per day and kind, as a
printable report and a spreadsheet. The ministry publishes no layout, so the
columns are ours."""

import base64
import calendar
import io
from datetime import date

import openpyxl
from babel.dates import format_date

from odoo import fields, models
from odoo.tools.misc import babel_locale_parse

from odoo.addons.l10n_do_payroll.models.figure import format_day

from ..models import hours as engine

MONTHS = [
    ("1", "January"),
    ("2", "February"),
    ("3", "March"),
    ("4", "April"),
    ("5", "May"),
    ("6", "June"),
    ("7", "July"),
    ("8", "August"),
    ("9", "September"),
    ("10", "October"),
    ("11", "November"),
    ("12", "December"),
]


class OvertimeList(models.TransientModel):
    _name = "l10n_do.payroll.dgt2"
    _description = "Overtime list (DGT-2)"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    year = fields.Integer(
        required=True, default=lambda self: fields.Date.context_today(self).year
    )
    month = fields.Selection(
        MONTHS,
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    file_data = fields.Binary(string="Spreadsheet", readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    def _l10n_do_bounds(self):
        self.ensure_one()
        month = int(self.month)
        start = date(self.year, month, 1)
        return start, start.replace(day=calendar.monthrange(self.year, month)[1])

    def _l10n_do_period(self):
        """The month as a reader says it, in the user's language."""
        self.ensure_one()
        locale = babel_locale_parse(self.env.lang or "en_US")
        return format_date(self._l10n_do_bounds()[0], "LLLL 'de' y", locale=locale)

    def _l10n_do_rows(self):
        """One entry per employee with approved overtime in the month:
        employee, cédula, position, (day, hours at 35 %, hours at 100 %, total)
        per day, and the totals."""
        self.ensure_one()
        start, end = self._l10n_do_bounds()
        results = (
            self.env["l10n_do.payroll.hours.result"]
            .sudo()
            .search(
                [
                    ("sheet_id.company_id", "=", self.company_id.id),
                    ("sheet_id.state", "in", ("aprobada", "pagada")),
                    ("date", ">=", start),
                    ("date", "<=", end),
                    ("code", "in", (engine.HEX35, engine.HEX100)),
                ],
                order="date, id",
            )
        )
        by_employee = {}
        for result in results:
            days = by_employee.setdefault(result.sheet_id.employee_id, {})
            hours = days.setdefault(result.date, [0.0, 0.0])
            hours[0 if result.code == engine.HEX35 else 1] += result.hours
        rows = []
        for employee in sorted(by_employee, key=lambda e: (e.name, e.id)):
            days = [
                (day, round(h35, 2), round(h100, 2), round(h35 + h100, 2))
                for day, (h35, h100) in sorted(by_employee[employee].items())
            ]
            rows.append(
                {
                    "employee": employee,
                    "cedula": employee.identification_id or "",
                    "position": employee.job_title or employee.job_id.name or "",
                    "days": days,
                    "totals": tuple(
                        round(sum(day[index] for day in days), 2) for index in (1, 2, 3)
                    ),
                }
            )
        return rows

    @staticmethod
    def _l10n_do_day(day):
        return format_day(day)

    def action_print(self):
        self.ensure_one()
        return self.env.ref(
            "l10n_do_payroll_overtime.action_report_dgt2"
        ).report_action(self)

    def action_spreadsheet(self):
        """The list as an .xlsx file, one row per employee and day."""
        self.ensure_one()
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = "DGT-2"
        sheet.append([self.env._("Overtime list (DGT-2)")])
        sheet.append([self.company_id.name, self.company_id.vat or ""])
        sheet.append([self._l10n_do_period()])
        sheet.append([])
        sheet.append(
            [
                self.env._("Employee"),
                self.env._("Cédula"),
                self.env._("Position"),
                self.env._("Date"),
                self.env._("Hours at 35 %"),
                self.env._("Hours at 100 %"),
                self.env._("Total"),
            ]
        )
        for row in self._l10n_do_rows():
            for day, h35, h100, total in row["days"]:
                sheet.append(
                    [
                        row["employee"].name,
                        row["cedula"],
                        row["position"],
                        format_day(day),
                        h35,
                        h100,
                        total,
                    ]
                )
        stream = io.BytesIO()
        book.save(stream)
        start, _end = self._l10n_do_bounds()
        self.write(
            {
                "file_data": base64.b64encode(stream.getvalue()),
                "file_name": f"DGT-2_{start.strftime('%Y-%m')}.xlsx",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/file_data/"
            f"{self.file_name}?download=true",
            "target": "self",
        }
