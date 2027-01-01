# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R74: every user-visible string of the module reads in Spanish, with the texts
of Appendix A."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import MODULE, DoPaymentCase


@tagged("post_install", "-at_install")
class TestSpanish(DoPaymentCase):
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

    def label(self, model, field):
        return self.env[model]._fields[field]._description_string(self.env)

    def test_appendix_a_labels(self):
        """The labels Appendix A names read as it says."""
        self.assertEqual(
            self.label("hr.employee", "l10n_do_transfer_accepted_date"),
            "Aceptó el pago por transferencia el",
        )
        self.assertEqual(
            self.label("hr.employee", "l10n_do_transfer_document"),
            "Documento de aceptación",
        )
        self.assertEqual(
            self.label("res.config.settings", "l10n_do_payroll_bank_contact"),
            "Datos de contacto del empleado en el archivo del banco",
        )
        options = dict(
            self.env["res.company"]
            ._fields["l10n_do_payroll_bank_contact"]
            ._description_selection(self.env)
        )
        self.assertEqual(
            options, {"none": "Ninguno", "work": "Correo y móvil de trabajo"}
        )

    def test_db1_in_spanish(self):
        """Appendix A, decision DB1: question and options; codes stay."""
        decision = self.env.ref(f"{MODULE}.decision_db1")
        self.assertEqual(
            decision.question,
            "¿Cómo consta que el salario puede pagarse por transferencia bancaria?",
        )
        individual, agreement = decision.option_ids
        self.assertEqual(individual.code, "aceptacion_individual")
        self.assertEqual(
            individual.name,
            "Cada empleado acepta cobrar por transferencia; se anota la fecha en su "
            "ficha.",
        )
        self.assertIn("Convenio 95 de la OIT, art. 5", individual.basis)
        self.assertIn("Código de Trabajo, art. 196", individual.basis)
        self.assertEqual(agreement.code, "convenio_colectivo")
        self.assertEqual(
            agreement.name,
            "Un contrato colectivo o un laudo arbitral dispone el pago por "
            "transferencia; anote su referencia.",
        )
        self.assertEqual(agreement.basis, "Convenio 95 de la OIT, art. 5.")

    def test_views_in_spanish(self):
        """The employee form and the settings page."""
        arch = (
            self.env["hr.employee"]
            .with_user(self.manager)
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("Pago por transferencia", arch)
        arch = self.env["res.config.settings"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn(
            "Lo que el archivo de Banesco de una orden de nómina indica para "
            "contactar a cada empleado.",
            arch,
        )
