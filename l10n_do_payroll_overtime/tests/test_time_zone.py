# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R40 of specs/l10n_do_payroll_statutory_pay.md (issue #347): each interval
shows its times as text in the company's time zone, and the sheet names that
zone. Acceptance test C18; the browser's side is tour F4 (test_tours.py)."""

from datetime import datetime

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase


@tagged("post_install", "-at_install")
class TestTimeZone(DoOvertimeCase):
    def test_c18_interval_in_the_company_zone(self):
        """C18 (R40): 2026-03-09 08:00 to 12:00 reads "09/03/2026 08:00" and
        "09/03/2026 12:00", and the sheet names America/Santo_Domingo, with
        its offset (-04:00) at noon on the week's Monday."""
        sheet = self.sheet(
            self.eva, D(2026, 3, 9), [(0, "08:00", "12:00")], approve=False
        )
        line = sheet.line_ids
        self.assertEqual(line.start, datetime(2026, 3, 9, 12, 0))
        self.assertEqual(line.start_local, "09/03/2026 08:00")
        self.assertEqual(line.end_local, "09/03/2026 12:00")
        self.assertEqual(sheet.tz_name, "America/Santo_Domingo")
        self.assertEqual(sheet.tz_offset, -240)
        self.assertEqual(sheet.tz_reference, datetime(2026, 3, 9, 16, 0))
        self.assertEqual(
            sheet.with_context(lang="es_DO").tz_mismatch_note,
            "Su navegador está en otra zona horaria que la empresa "
            "(America/Santo_Domingo): las columnas Inicio y Fin de los "
            "intervalos muestran la hora del navegador. Las horas de esta hoja "
            "son las de la zona horaria de la empresa, como las muestran las "
            "columnas Inicio (local) y Fin (local).",
        )

    def test_r40_another_company_zone(self):
        """R40: the text follows the company's zone, not the user's: with the
        company on UTC the same moment reads 12:00."""
        sheet = self.sheet(
            self.eva, D(2026, 3, 9), [(0, "08:00", "12:00")], approve=False
        )
        self.company.partner_id.tz = "UTC"
        sheet.invalidate_recordset()
        sheet.line_ids.invalidate_recordset()
        self.assertEqual(sheet.line_ids.start_local, "09/03/2026 12:00")
        self.assertEqual(sheet.tz_name, "UTC")
        self.assertEqual(sheet.tz_offset, 0)
