# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "payroll_rule_time_parameter"


@tagged("post_install", "-at_install")
class TestSpanish(TransactionCase):
    """Issue #239: every user-visible string has a Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["base_time_parameter", MODULE], ["es_DO"], overwrite=True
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

    def test_es_menu_and_help(self):
        """The Payroll menu and the help of the salary rule form read in
        Spanish."""
        menu = self.env.ref(f"{MODULE}.menu_action_base_time_parameter")
        self.assertEqual(menu.with_context(lang="es_DO").name, "Parámetros de reglas")
        arch = (
            self.env["hr.salary.rule"]
            .with_context(lang="es_DO")
            .get_view(self.env.ref("payroll.hr_salary_rule_view_form").id, "form")[
                "arch"
            ]
        )
        self.assertIn("El valor en otra fecha", arch)
        self.assertIn('payslip.rule_parameter("CODE", get="date")', arch)
