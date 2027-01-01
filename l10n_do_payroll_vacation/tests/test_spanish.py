# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R91: every user-visible string of the module reads in Spanish (Appendices A
and C)."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import MODULE, DoVacationCase

QUESTIONS = {
    "D18": "¿Cómo cuenta un sábado de media jornada en los días de vacaciones?",
    "D19": "Con pagos ordinarios variables, ¿qué salario diario se usa para las "
    "vacaciones?",
    "D20": "¿Cuándo se pagan vacaciones proporcionales por un año de servicio "
    "incompleto?",
}


@tagged("post_install", "-at_install")
class TestSpanish(DoVacationCase):
    def test_es_po_complete(self):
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

    def test_decisions(self):
        """Appendix A: the questions of D18 to D20, in Spanish, with their
        options in the spec's order."""
        Decision = self.es(self.env["l10n_do.payroll.decision"])
        for code, question in QUESTIONS.items():
            with self.subTest(code=code):
                decision = Decision.search([("code", "=", code)])
                self.assertEqual(decision.question, question)
                self.assertTrue(all(decision.option_ids.mapped("basis")))
        self.assertEqual(
            Decision.search([("code", "=", "D18")]).option_ids.mapped("code"),
            ["medio_dia", "dia_completo"],
        )
        self.assertEqual(
            Decision.search([("code", "=", "D19")]).option_ids.mapped("code"),
            ["salario_fijo", "ultimo_mes", "promedio_12_meses"],
        )
        self.assertEqual(
            Decision.search([("code", "=", "D20")]).option_ids.mapped("code"),
            ["escala_180_siempre", "escala_180_primer_anio"],
        )

    def test_menus_and_labels(self):
        """Appendix C: "Vacaciones", "Saldo inicial", "Nómina › Vacaciones ›
        Vacaciones pendientes", "Plan anual de vacaciones"."""
        ref = self.es(self.env["ir.ui.menu"]).env.ref
        self.assertEqual(ref(f"{MODULE}.menu_vacation").name, "Vacaciones")
        self.assertEqual(
            ref(f"{MODULE}.menu_pending_vacations").name, "Vacaciones pendientes"
        )
        self.assertEqual(
            ref(f"{MODULE}.menu_vacation_plan").name, "Plan anual de vacaciones"
        )
        self.assertEqual(ref(f"{MODULE}.menu_vacation_opening").name, "Saldo inicial")
        self.assertEqual(ref(f"{MODULE}.leave_type_vacation").name, "Vacaciones")
        fields = self.es(self.Allocation).env["hr.leave.allocation"]._fields
        rules = dict(
            fields["l10n_do_vacation_rule"]._description_selection(
                self.es(self.Allocation).env
            )
        )
        self.assertEqual(rules["opening"], "Saldo inicial")
