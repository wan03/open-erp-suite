# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import SendTimeCase


@tagged("post_install", "-at_install")
class TestTranslations(SendTimeCase):
    """Section 1: every new user-visible string has a Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["automation_oca_send_time"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy."""
        po = PoFileReader(file_path("automation_oca_send_time/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_r64_summary_and_indicator_es(self):
        """R64: the summary and the "moved" indicator are in Spanish."""
        _s1, q1 = self._create_s1()
        q1_es = q1.with_context(lang="es_DO")
        self.assertEqual(
            q1_es.send_time_summary,
            "Se ejecuta de lunes a viernes, de 09:00 a 17:00, en la zona horaria "
            "del destinatario (si no la tiene: UTC)",
        )
        env_es = self.env(context=dict(self.env.context, lang="es_DO"))
        self.assertEqual(
            env_es._("Moved to the sending window"), "Movido a la ventana de envío"
        )
        description = env_es["automation.configuration.step"].fields_get(
            ["send_time_mode"], ["string", "selection"]
        )["send_time_mode"]
        self.assertEqual(description["string"], "Horario")
        self.assertEqual(
            dict(description["selection"])["window"], "Dentro de una ventana de envío"
        )
