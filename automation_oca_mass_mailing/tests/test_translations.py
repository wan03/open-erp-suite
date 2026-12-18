# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """The module ships Spanish (i18n/es.po), which es_DO uses (issue #147)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["automation_oca_mass_mailing"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy."""
        # PoFileReader merges the module's POT into the PO file.
        po = PoFileReader(file_path("automation_oca_mass_mailing/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_r16_r17_sms_step_terms(self):
        """R16, R17: the opt-out option and the SMS triggers are in Spanish."""
        step_model = self.env_es["automation.configuration.step"]
        fields_es = step_model.fields_get(["sms_allow_unsubscribe"], ["string"])
        self.assertEqual(
            fields_es["sms_allow_unsubscribe"]["string"],
            "Agregar un enlace para darse de baja",
        )
        trigger_types = step_model._trigger_types()
        self.assertEqual(trigger_types["sms_click"]["name"], "Enlace del SMS clicado")
        self.assertEqual(
            trigger_types["sms_not_clicked"]["name"], "Enlace del SMS no clicado"
        )
        self.assertEqual(trigger_types["sms_bounce"]["name"], "SMS no entregable")

    def test_r15_r36_step_form(self):
        """R15, R36: the step form's mailing button and statistics page are in
        Spanish."""
        arch = self.env_es.ref(
            "automation_oca_mass_mailing.automation_configuration_step_form_view"
        ).arch
        self.assertIn("Abrir el envío del paso", arch)
        self.assertIn("Estadísticas", arch)

    def test_r44_optout_paragraph(self):
        """R44: the opt-out paragraph appended to emails is in Spanish."""
        paragraph = self.env_es["mail.mail"]._get_automation_optout_paragraph(
            "https://example.com/unsubscribe"
        )
        self.assertIn("¿Ya no desea recibir estos correos?", paragraph)
        self.assertIn("Dese de baja aquí.", paragraph)
