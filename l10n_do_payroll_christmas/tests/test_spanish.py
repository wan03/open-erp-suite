# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R91 of specs/l10n_do_payroll_statutory_pay.md: every user-visible string
of the module reads in Spanish, with the texts of Appendix C."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import MODULE, DoChristmasCase


@tagged("post_install", "-at_install")
class TestSpanish(DoChristmasCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's template has a Spanish translation, none
        fuzzy, and the translation file has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_menus_labels_and_documents(self):
        """Appendix C: menus, the structure, its pay items, the run option,
        the differences' action and the statement read in Spanish."""
        ref = self.es.ref
        self.assertEqual(ref(f"{MODULE}.menu_christmas").name, "Navidad")
        self.assertEqual(ref(f"{MODULE}.menu_christmas_runs").name, "Nómina de Navidad")
        self.assertEqual(
            ref(f"{MODULE}.menu_christmas_differences").name, "Diferencias"
        )
        self.assertEqual(
            ref(f"{MODULE}.structure_christmas").name, "Salario de Navidad RD"
        )
        self.assertEqual(ref(f"{MODULE}.rule_do_nav").name, "Salario de Navidad")
        self.assertEqual(
            ref(f"{MODULE}.rule_do_nav_extra").name, "Salario de Navidad adicional"
        )
        self.assertEqual(
            ref(f"{MODULE}.action_report_constancia_navidad").name,
            "Constancia de salario de Navidad",
        )
        run = self.es["hr.payslip.run"]._fields["l10n_do_christmas_uncapped"]
        self.assertEqual(
            run._description_string(self.es), "Pagar la doceava parte sin tope"
        )
        arch = self.es["l10n_do.payroll.christmas.difference"].get_views(
            [(False, "list")]
        )["views"]["list"]["arch"]
        self.assertIn("Crear complemento", arch)
        form = self.es["hr.payslip.run"].get_views(
            [(ref(f"{MODULE}.christmas_run_view_form").id, "form")]
        )["views"]["form"]["arch"]
        self.assertIn("Agregar empleados", form)

    def test_appendix_c_messages(self):
        """Appendix C: N-W1, N-I1, N-I2, N-I3 and N-E1 as the payslip records
        them, in Spanish."""
        self.use("D11", "minimo_empresa")
        self.use("D12", "exento_hasta_doceava")
        self.year_history(self.gerardo, 400000.0)
        slip = self.christmas(
            self.gerardo,
            pay_date=D(2026, 12, 21),
            inputs={"DO_NAV_EXTRA": 300000.0},
            compute=False,
        )
        slip.with_context(lang="es_DO").compute_sheet()
        [late] = self.messages(slip, "N-W1")
        self.assertEqual(
            late,
            "El salario de Navidad se paga a más tardar el 20 de diciembre (CT art. "
            "220). Fecha de pago: 21/12/2026.",
        )
        [capped] = self.messages(slip, "N-I1")
        self.assertTrue(
            capped.startswith(
                "Salario de Navidad limitado a cinco salarios mínimos: 137,448.00 ("
            ),
            capped,
        )
        self.assertEqual(
            self.messages(slip, "N-I2"),
            ["Mes proyectado con el salario vigente: 12/2026, 400,000.00."],
        )
        # 137,448.00 + 300,000.00 above one twelfth (400,000.00): 37,448.00.
        self.assertEqual(
            self.messages(slip, "N-I3"),
            ["Salario de Navidad exento: 400,000.00. Parte gravada: 37,448.00."],
        )
        slip.action_payslip_done()
        second = self.christmas(self.gerardo, compute=False)
        second.with_context(lang="es_DO").compute_sheet()
        self.assertEqual(
            self.messages(second, "N-E1"),
            [
                f"Gerardo Gerente Mota ya tiene un salario de Navidad confirmado "
                f"para 2026: {slip.number}."
            ],
        )
