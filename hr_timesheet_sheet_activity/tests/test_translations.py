# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "hr_timesheet_sheet_activity"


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

    def test_reminder_names_in_spanish(self):
        """T4: the three reminders and the settings entry read in Spanish."""
        names = {
            "activity_sheet_submission": "Enviar hoja de horas",
            "activity_sheet_resubmission": "Volver a enviar hoja de horas",
            "activity_sheet_review": "Revisar hoja de horas",
        }
        for xmlid, name in names.items():
            self.assertEqual(self.env_es.ref(f"{MODULE}.{xmlid}").name, name)
        action = self.env_es.ref(
            f"{MODULE}.action_view_hr_timesheet_sheet_mail_activity_types"
        )
        self.assertEqual(action.name, "Tipos de actividad")
