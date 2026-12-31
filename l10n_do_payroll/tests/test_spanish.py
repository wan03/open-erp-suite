# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Every user-visible string reads in Spanish (issue #253; Appendix D)."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import DoPayrollCase

MODULE = "l10n_do_payroll"


@tagged("post_install", "-at_install")
class TestSpanish(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._spanish()
        cls.es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the template has a Spanish translation, none fuzzy,
        and the translation file has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_appendix_d_labels(self):
        """The labels Appendix D names read as it says."""
        employee = self.es["hr.employee"]._fields
        version = self.es["hr.version"]._fields
        company = self.es["res.company"]._fields
        setup = self.es["l10n_do.payroll.setup"]._fields
        payslip = self.es["hr.payslip"]._fields

        def label(fields, name):
            return fields[name]._description_string(self.es)

        self.assertEqual(
            label(employee, "l10n_do_contributes"), "Cotiza a la Seguridad Social"
        )
        self.assertEqual(
            label(employee, "l10n_do_dependant_ids"), "Dependientes adicionales"
        )
        self.assertEqual(
            label(employee, "l10n_do_withholding_agent_ids"),
            "Agente de retención del ISR",
        )
        self.assertEqual(label(employee, "l10n_do_credit_ids"), "Créditos de ISR")
        self.assertEqual(
            label(version, "l10n_do_min_wage_exception"),
            "Motivo de excepción al salario mínimo",
        )
        self.assertEqual(
            label(setup, "size"), "Tamaño de la empresa (CNS)"
        )
        self.assertEqual(label(company, "l10n_do_payroll_sector"), "Sector salarial")
        self.assertIn("Tasa SRL", label(setup, "srl_rate"))
        self.assertEqual(label(payslip, "l10n_do_check_ids"), "Comprobaciones")

    def test_menus_and_structure(self):
        """Menus, the shipped structure, schedule and pay items are Spanish."""
        ref = self.es.ref
        self.assertEqual(
            ref("l10n_do_payroll.menu_setup").name, "Ajustes de nómina dominicana"
        )
        self.assertEqual(ref("l10n_do_payroll.menu_figures").name, "Cifras legales")
        self.assertEqual(
            ref("l10n_do_payroll.menu_decisions").name, "Decisiones legales"
        )
        self.assertEqual(
            ref("l10n_do_payroll.structure_monthly").name, "Nómina mensual RD"
        )
        self.assertEqual(
            ref("l10n_do_payroll.calendar_rd_44").name, "Jornada RD 44 horas"
        )
        names = {
            rule.code: rule.name
            for rule in ref("l10n_do_payroll.structure_monthly").rule_ids
        }
        self.assertEqual(names["DO_NETO"], "Neto a pagar")
        self.assertEqual(names["DO_COSTO_PAT"], "Costo patronal")
        self.assertEqual(names["DO_DEP"], "Dependientes adicionales")
        self.assertEqual(names["DO_SAL"], "Salario")
