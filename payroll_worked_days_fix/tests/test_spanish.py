# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import PayrollFixCase

MODULE = "payroll_worked_days_fix"


@tagged("post_install", "-at_install")
class TestSpanish(PayrollFixCase):
    """Issue #239: every user-visible string has a Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["payroll", MODULE], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the template has a Spanish translation, none fuzzy."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_es_worked_day_lines(self):
        """The lines this module writes read in Spanish: the zero line of a
        version outside the period, and the holiday line."""
        self.version.contract_date_end = date(2026, 5, 31)
        Payslip = self.env["hr.payslip"].with_context(lang="es_DO")
        work = Payslip.get_worked_day_lines(
            self.version, date(2026, 6, 1), date(2026, 6, 30)
        )
        self.assertEqual(work[0]["name"], "Días de trabajo normales pagados al 100%")
        self.version.contract_date_end = False
        self._company_holiday(date(2026, 6, 4))
        lines = self._lines(
            Payslip.get_worked_day_lines(
                self.version, date(2026, 6, 1), date(2026, 6, 30)
            )
        )
        self.assertEqual(lines["GLOBAL"]["name"], "Permisos globales")
