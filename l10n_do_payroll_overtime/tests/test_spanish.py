# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R91: every user-visible string reads in Spanish; Appendix C and the
questions of Appendix A give the texts."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import DoOvertimeCase

MODULE = "l10n_do_payroll_overtime"


@tagged("post_install", "-at_install")
class TestSpanish(DoOvertimeCase):
    def test_r91_es_po_complete(self):
        """Every term of the module's own template has a Spanish translation,
        none fuzzy, and the translation has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_r91_appendix_c_labels(self):
        """Menus, buttons, states and choices read as Appendix C says."""
        es = self.es
        self.assertEqual(es.ref(f"{MODULE}.menu_hours").name, "Horas")
        self.assertEqual(es.ref(f"{MODULE}.menu_hours_sheets").name, "Hojas de horas")
        sheet = es["l10n_do.payroll.hours.sheet"]
        states = dict(sheet._fields["state"]._description_selection(es))
        self.assertEqual(
            states,
            {"borrador": "Borrador", "aprobada": "Aprobada", "pagada": "Pagada"},
        )
        line = es["l10n_do.payroll.hours.line"]
        choices = dict(line._fields["rest_choice"]._description_selection(es))
        self.assertEqual(
            choices,
            {"pago": "Pago", "descanso_compensatorio": "Descanso compensatorio"},
        )
        self.assertEqual(
            es.ref(f"{MODULE}.menu_dgt2").name, "Horas extraordinarias (DGT-2)"
        )
        self.assertEqual(
            es.ref(f"{MODULE}.menu_dgt2").parent_id,
            es.ref("l10n_do_payroll.menu_reports"),
        )
        arch = sheet.get_view(es.ref(f"{MODULE}.hours_sheet_view_form").id)["arch"]
        self.assertIn('string="Aprobar"', arch)
        self.assertIn('string="Cargar asistencias"', arch)

    def test_r91_decision_questions(self):
        """The questions of D14 to D17 are those of Appendix A."""
        questions = {
            "D14": "¿Qué horas son extraordinarias?",
            "D15": "¿Qué horas reciben el aumento por trabajo nocturno?",
            "D16": "¿Cuánto se paga por hora trabajada en un día feriado?",
            "D17": "¿Cuánto se paga por hora trabajada en el descanso semanal, "
            "cuando el trabajador elige el pago?",
        }
        Decision = self.es["l10n_do.payroll.decision"]
        for code, question in questions.items():
            with self.subTest(code=code):
                decision = Decision.search([("code", "=", code)])
                self.assertEqual(decision.question, question)
                self.assertEqual(len(decision.option_ids), 2)
                self.assertFalse(decision.answer_ids, "no option is pre-selected")
                for option in decision.option_ids:
                    self.assertNotEqual(
                        option.with_context(lang="en_US").name, option.name
                    )
