# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Every new user-visible string has a Spanish translation (spec section
    1), which es_DO uses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["automation_oca_ab_test"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy, and the POT and es.po have the same terms."""
        pot = PoFileReader(
            file_path("automation_oca_ab_test/i18n/automation_oca_ab_test.pot")
        ).pofile
        po = PoFileReader(file_path("automation_oca_ab_test/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in pot}, {entry.msgid for entry in po}
        )

    def test_ab_terms(self):
        """R40, R41, R45, R47: the A/B settings, the held indicator and the
        winner button are in Spanish."""
        Step = self.env_es["automation.configuration.step"]
        descriptions = Step.fields_get(
            ["ab_enabled", "ab_mode"], ["string", "selection"]
        )
        self.assertEqual(descriptions["ab_enabled"]["string"], "Prueba A/B")
        self.assertEqual(
            dict(descriptions["ab_mode"]["selection"])["winner"], "Elegir una ganadora"
        )
        arch = self.env_es.ref(
            "automation_oca_ab_test.automation_step_variant_form_view"
        ).arch
        self.assertIn("Usar esta versión", arch)
        record_step = self.env_es["automation.record.step"].new({"ab_held": True})
        self.assertIn(
            "Retenido para la prueba A/B",
            [action["name"] for action in record_step._get_step_actions()],
        )
