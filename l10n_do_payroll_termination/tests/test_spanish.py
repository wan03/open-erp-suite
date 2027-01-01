# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R91: every user-visible string of the module reads in Spanish, with the
texts of Appendix C."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import TERMINATION, DoTerminationCase

MODULE = "l10n_do_payroll_termination"


@tagged("post_install", "-at_install")
class TestSpanish(DoTerminationCase):
    def test_r91_es_po_complete(self):
        """Every term of the module's template has a Spanish translation, none
        fuzzy, and the translation has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_r91_art82_ordinals(self):
        """Issue #345, question 2: the ordinals of art. 82 are shown by their
        number only, in Spanish too."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        field = es[TERMINATION]._fields["art82_ordinal"]
        self.assertEqual(
            dict(field._description_selection(es)),
            {str(number): f"Ordinal {number}" for number in range(1, 6)},
        )

    def test_r91_appendix_c_labels(self):
        """The labels, menu, states and documents of Appendix C."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        fields = es[TERMINATION]._fields

        def label(name):
            return fields[name]._description_string(es)

        self.assertEqual(label("reason"), "Motivo")
        self.assertEqual(label("date_communicated"), "Fecha de comunicación")
        self.assertEqual(label("date_end"), "Fecha de terminación")
        self.assertEqual(label("notice_days_given"), "Días de preaviso dados")
        self.assertEqual(
            label("date_ministry"), "Comunicación al Ministerio de Trabajo"
        )
        self.assertEqual(label("payee_ids"), "Beneficiarios")
        self.assertEqual(
            label("contributory_pension"), "¿Pensión del régimen contributivo?"
        )
        self.assertEqual(
            dict(fields["state"]._description_selection(es)),
            {
                "borrador": "Borrador",
                "confirmada": "Confirmada",
                "liquidada": "Liquidada",
                "pagada": "Pagada",
            },
        )
        self.assertEqual(es.ref(f"{MODULE}.menu_terminations").name, "Terminaciones")
        self.assertEqual(
            es.ref(f"{MODULE}.report_certificado_trabajo").name,
            "Certificado de trabajo",
        )

    def test_r91_settlement_in_spanish(self):
        """R91, Appendix B: the settlement's pay items, the record's settlement
        buttons and fields, the settlement document and the payslip's tab
        read in Spanish."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        for xmlid, name in (
            ("rule_do_preav", "Indemnización por omisión del preaviso"),
            ("rule_do_ces", "Auxilio de cesantía"),
            ("rule_do_asist", "Asistencia económica"),
            ("rule_do_atraso", "Días de salario por pago tardío"),
            ("rule_do_term_extra", "Pago adicional por terminación"),
            ("rule_do_preav_trab", "Descuento por preaviso omitido"),
            ("report_liquidacion", "Liquidación de prestaciones laborales"),
        ):
            with self.subTest(xmlid=xmlid):
                self.assertEqual(es.ref(f"{MODULE}.{xmlid}").name, name)
        fields = es[TERMINATION]._fields
        for field, label in (
            ("settlement_id", "Liquidación"),
            ("pay_deadline", "Plazo de pago"),
            ("date_paid", "Neto pagado el"),
            ("late_days_further", "Días de atraso pendientes"),
        ):
            with self.subTest(field=field):
                self.assertEqual(fields[field]._description_string(es), label)
        arch = es[TERMINATION].get_views([(False, "form")])["views"]["form"]["arch"]
        for text in (
            "Crear liquidación",
            "Crear complemento por atraso",
            "Liquidación de prestaciones laborales",
            "Constancia de salario de Navidad",
        ):
            with self.subTest(text=text):
                self.assertIn(text, arch)
        slip = es["hr.payslip"]._fields
        for field, label in (
            ("l10n_do_term_adw", "Salario diario promedio"),
            ("l10n_do_term_deadline", "Plazo de pago"),
        ):
            with self.subTest(field=field):
                self.assertEqual(slip[field]._description_string(es), label)

    def test_r91_form_in_spanish(self):
        """The form reads in Spanish: the table of what each reason pays, the
        buttons and the reason names."""
        arch = (
            self.env[TERMINATION]
            .with_context(lang="es_DO")
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        for text in (
            "Qué paga cada motivo",
            "Desahucio ejercido por el empleador",
            "Preaviso",
            "Auxilio de cesantía",
            "Asistencia económica",
            "Confirmar",
            "Certificado de trabajo",
            "Beneficiarios",
        ):
            with self.subTest(text=text):
                self.assertIn(text, arch)
