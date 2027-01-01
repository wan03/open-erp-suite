# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R50, R61: the leave type "Vacaciones" and the yearly vacation plan, with
acceptance test D8."""

import base64
import io
import zipfile

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoVacationCase


@tagged("post_install", "-at_install")
class TestVacationPlan(DoVacationCase):
    def test_d8_leave_type(self):
        """D8 (R50): the leave type "Vacaciones" has TSS change code VC, counts
        in days and needs allocations."""
        leave_type = self.es(self.vacation_type)
        self.assertEqual(leave_type.name, "Vacaciones")
        self.assertEqual(
            (
                leave_type.l10n_do_tss_change_code,
                leave_type.request_unit,
                leave_type.requires_allocation,
                leave_type.l10n_do_vacation,
            ),
            ("VC", "day", True, True),
        )

    def test_d8_plan(self):
        """D8 (R61): the 2027 plan lists Tomás with his cédula, position and
        planned vacation, printed and as a spreadsheet."""
        self.use("D18", "medio_dia")
        self.tomas.job_title = "Analista de pruebas"
        self.Employee.l10n_do_create_vacation_allocations(D(2027, 1, 1))
        self.vacation(self.tomas, D(2027, 3, 1), D(2027, 3, 12))
        plan = self.es(self.env["l10n_do.payroll.vacation.plan"]).create(
            {"year": 2027, "company_id": self.company.id}
        )
        rows = {row["employee"]: row for row in plan._l10n_do_rows()}
        self.assertEqual(
            rows["Tomás Licencia Ortiz"],
            {
                "employee": "Tomás Licencia Ortiz",
                "cedula": "99900000110",
                "position": "Analista de pruebas",
                "periods": ["01/03/2027 al 12/03/2027 (10.5 días)"],
            },
        )
        self.assertEqual(rows["Ana Ficticia Pérez"]["periods"], [])
        html = (
            self.env["ir.actions.report"]
            .with_context(lang="es_DO")
            ._render_qweb_html(
                "l10n_do_payroll_vacation.action_report_vacation_plan", plan.ids
            )[0]
            .decode()
        )
        for text in (
            "Plan anual de vacaciones",
            "Tomás Licencia Ortiz",
            "99900000110",
            "Analista de pruebas",
            "01/03/2027 al 12/03/2027 (10.5 días)",
        ):
            self.assertIn(text, html)
        plan.action_export()
        book = zipfile.ZipFile(io.BytesIO(base64.b64decode(plan.file_data)))
        strings = book.read("xl/sharedStrings.xml").decode()
        for text in ("Tomás Licencia Ortiz", "99900000110", "Analista de pruebas"):
            self.assertIn(text, strings)
        self.assertTrue(plan.file_name.endswith(".xlsx"))
