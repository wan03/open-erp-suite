# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "hr_employee_calendar_planning"


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Every user-visible string of the module is in Spanish (issue #299), which
    es_DO uses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_covers_the_module_template(self):
        """Every term of the module's own .pot has a Spanish translation in es.po,
        neither empty nor fuzzy."""

        def entries(path):
            return {
                (entry.msgctxt, entry.msgid): entry
                for entry in PoFileReader(file_path(path)).pofile
            }

        template = entries(f"{MODULE}/i18n/{MODULE}.pot")
        spanish = entries(f"{MODULE}/i18n/es.po")
        missing = [
            key[1]
            for key in template
            if key not in spanish
            or not spanish[key].msgstr
            or "fuzzy" in spanish[key].flags
        ]
        self.assertFalse(missing)

    def test_planning_screen_in_spanish(self):
        """The planning lines and the planning wizard read in Spanish."""
        fields = self.env_es["hr.employee"].fields_get(["calendar_ids"], ["string"])
        self.assertEqual(fields["calendar_ids"]["string"], "Plan de Horario")
        wizard = self.env_es["ir.model"]._get("hr.employee.calendar.wizard")
        self.assertEqual(wizard.name, "Planificar el horario de varios empleados")
