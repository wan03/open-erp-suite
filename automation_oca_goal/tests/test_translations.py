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
            ["automation_oca_goal"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy."""
        po = PoFileReader(file_path("automation_oca_goal/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_goal_terms(self):
        """R10, R33, R35: the goal settings, figures and job are in Spanish."""
        Configuration = self.env_es["automation.configuration"]
        descriptions = Configuration.fields_get(
            ["goal_kind", "goal_reached_count"], ["string", "selection"]
        )
        self.assertEqual(descriptions["goal_kind"]["string"], "Objetivo")
        self.assertEqual(
            dict(descriptions["goal_kind"]["selection"])["related"],
            "Un registro relacionado",
        )
        self.assertEqual(descriptions["goal_reached_count"]["string"], "Alcanzados")
        arch = self.env_es.ref(
            "automation_oca_goal.automation_configuration_form_view"
        ).arch
        self.assertIn("Objetivo e ingresos", arch)
        self.assertIn("Comprobar objetivos ahora", arch)
        cron = self.env_es.ref("automation_oca_goal.ir_cron_check_goals")
        self.assertEqual(cron.name, "Automatización: comprobar objetivos")
