# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R48 of specs/l10n_do_payroll_statutory_pay.md: the quarterly limit of 80
overtime hours (H-W1) and the DGT-2 list, with acceptance tests C10 and C13."""

import base64
import io

import openpyxl

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase
from .test_overtime import C1, C3, C5

# A 45-hour week: Monday 08:00-12:00 and 13:00-18:00, the rest as scheduled
# (one overtime hour).
ONE_HOUR = (
    [(0, "08:00", "12:00"), (0, "13:00", "18:00")]
    + [
        (day, s, e)
        for day in range(1, 5)
        for s, e in (("08:00", "12:00"), ("13:00", "17:00"))
    ]
    + [(5, "08:00", "12:00")]
)


@tagged("post_install", "-at_install")
class TestQuarterLimit(DoOvertimeCase):
    def test_c10_more_than_80_hours_in_a_quarter(self):
        """C10 (R48): 81 overtime hours in weeks of January to March 2026: the
        last sheet and the March payslip warn H-W1 naming 81 and 80; both can
        be confirmed. The sheet that reaches exactly 80 does not warn."""
        sheets = self.Sheet
        for monday, intervals in (
            (D(2026, 1, 12), C3),
            (D(2026, 2, 2), C3),
            (D(2026, 2, 9), C1),
            (D(2026, 2, 16), C1),
            (D(2026, 3, 9), C1),
            (D(2026, 3, 16), C1),
        ):
            sheets |= self.sheet(self.eva, monday, intervals)
        self.assertEqual(
            sum(s.overtime_35_hours + s.overtime_100_hours for s in sheets), 80.0
        )
        self.assertFalse(sheets.filtered("quarter_warning"))
        last = self.sheet(self.eva, D(2026, 3, 23), ONE_HOUR, approve=False)
        message = (
            "Eva Turnos Rosario suma 81 horas extraordinarias en el trimestre; el "
            "límite es de 80 (CT art. 155)."
        )
        self.assertEqual(last.with_context(lang="es_DO").quarter_warning, message)
        last.action_approve()
        self.assertEqual(last.state, "aprobada")
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        slip.with_context(lang="es_DO").compute_sheet()
        self.assertEqual(self.checks(slip, "H-W1").mapped("message"), [message])
        self.assertEqual(self.checks(slip, "H-W1").severity, "warning")
        self.assertAmounts(slip, {"DO_HEX35": 13 * 337.50})
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")

    def test_r48_quarters_are_apart(self):
        """R48: the hours of another quarter do not count: 56 hours in March
        and 28 in April give no warning."""
        self.sheet(self.eva, D(2026, 3, 9), C3)
        self.sheet(self.eva, D(2026, 3, 16), C3)
        april = self.sheet(self.eva, D(2026, 4, 13), C3)
        self.assertFalse(april.quarter_warning)
        slip = self.payslip(self.eva, 2026, 4)
        self.assertFalse(self.checks(slip, "H-W1"))


@tagged("post_install", "-at_install")
class TestOvertimeList(DoOvertimeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eva.job_title = "Operadora de turnos"

    def _list(self, year=2026, month=3):
        return (
            self.env["l10n_do.payroll.dgt2"]
            .with_user(self.officer)
            .with_context(lang="es_DO")
            .create({"year": year, "month": str(month)})
        )

    def test_c13_dgt2_list(self):
        """C13 (R48): the DGT-2 list for March 2026 shows Eva, cédula
        99900000078, with the hours of tests C1, C3 and C5 by day and kind, as
        a printable report and as a spreadsheet. A draft sheet and another
        month are left out."""
        self.sheet(self.eva, D(2026, 3, 2), C1)
        self.sheet(self.eva, D(2026, 3, 16), C3)
        self.sheet(self.eva, D(2026, 3, 23), C5)
        self.sheet(self.nico, D(2026, 3, 2), C1, approve=False)
        self.sheet(self.eva, D(2026, 4, 6), C1)
        wizard = self._list()
        rows = wizard._l10n_do_rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            (row["employee"], row["cedula"], row["position"]),
            (self.eva, "99900000078", "Operadora de turnos"),
        )
        self.assertEqual(
            [(day, h35, h100) for day, h35, h100, _total in row["days"]],
            [
                (D(2026, 3, 2), 2.0, 0.0),
                (D(2026, 3, 3), 2.0, 0.0),
                (D(2026, 3, 4), 2.0, 0.0),
                (D(2026, 3, 16), 5.5, 0.0),
                (D(2026, 3, 17), 5.5, 0.0),
                (D(2026, 3, 18), 5.5, 0.0),
                (D(2026, 3, 19), 5.5, 0.0),
                (D(2026, 3, 20), 2.0, 3.5),
                (D(2026, 3, 21), 0.0, 0.5),
                (D(2026, 3, 23), 6.0, 0.0),
            ],
        )
        self.assertEqual(row["totals"], (36.0, 4.0, 40.0))

        # The printable report, in Spanish.
        html = (
            self.env["ir.actions.report"]
            .with_user(self.officer)
            .with_context(lang="es_DO")
            ._render_qweb_html("l10n_do_payroll_overtime.report_dgt2", wizard.ids)[0]
            .decode()
        )
        for text in (
            "Horas extraordinarias (DGT-2)",
            "Eva Turnos Rosario",
            "99900000078",
            "Operadora de turnos",
            "20/03/2026",
            "3.50",
            "40.00",
            "marzo de 2026",
        ):
            self.assertIn(text, html)
        self.assertNotIn("Nico Nocturno", html)
        action = wizard.action_print()
        self.assertEqual(action["report_name"], "l10n_do_payroll_overtime.report_dgt2")

        # The spreadsheet.
        action = wizard.action_spreadsheet()
        self.assertIn("/web/content/", action["url"])
        self.assertTrue(wizard.file_name.endswith(".xlsx"))
        book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.file_data)))
        sheet = book.active
        values = [
            [cell for cell in row if cell is not None]
            for row in sheet.iter_rows(values_only=True)
        ]
        self.assertIn(
            [
                "Empleado",
                "Cédula",
                "Cargo",
                "Fecha",
                "Horas al 35 %",
                "Horas al 100 %",
                "Total",
            ],
            values,
        )
        self.assertIn(
            [
                "Eva Turnos Rosario",
                "99900000078",
                "Operadora de turnos",
                "20/03/2026",
                2.0,
                3.5,
                5.5,
            ],
            values,
        )
        self.assertEqual(len([v for v in values if "Eva Turnos Rosario" in v]), 10)

    def test_r48_empty_month(self):
        """R48: a month without approved overtime gives an empty list."""
        self.assertEqual(self._list(2026, 5)._l10n_do_rows(), [])
