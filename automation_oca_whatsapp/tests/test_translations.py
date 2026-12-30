# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Every new user-visible string has a Spanish translation (section 1)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["automation_oca_whatsapp"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy."""
        po = PoFileReader(file_path("automation_oca_whatsapp/i18n/es.po")).pofile
        self.assertTrue(len(po) > 20)
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_r92_triggers_in_spanish(self):
        """R92: the WhatsApp triggers are in Spanish."""
        triggers = self.env_es["automation.configuration.step"]._trigger_types()
        self.assertEqual(triggers["whatsapp_read"]["name"], "WhatsApp leído")
        self.assertEqual(
            triggers["whatsapp_not_replied"]["name"], "WhatsApp sin respuesta"
        )

    def test_r84_reason_in_spanish(self):
        """R84: a block reason of this module is in Spanish."""
        Step = self.env_es["automation.record.step"]
        self.assertEqual(
            Step._whatsapp_reason("whatsapp_number_missing"),
            "El documento no tiene un número de teléfono para WhatsApp.",
        )
