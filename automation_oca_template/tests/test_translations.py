# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from ..models.builtin_content import BUILTIN_CONTENTS, plain
from .common import TemplateCase


@tagged("post_install", "-at_install")
class TestTranslations(TemplateCase):
    """Section 1 and R74: every new user-visible string has a Spanish
    translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["automation_oca_template"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation in es.po,
        none fuzzy, and the POT and es.po have the same terms."""
        po = PoFileReader(file_path("automation_oca_template/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("automation_oca_template/i18n/automation_oca_template.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po}, {entry.msgid for entry in pot}
        )

    def test_r74_builtin_texts_es(self):
        """R74: every text of the built-in templates' steps and messages has a
        Spanish translation."""
        Template = self.env["automation.template"]
        texts = set()
        for content in BUILTIN_CONTENTS.values():
            content = plain(content)
            texts.add(content["name"])
            for step in Template._iter_steps(content["steps"]):
                texts.add(step["name"])
                if step["activity_summary"]:
                    texts.add(step["activity_summary"])
            for kind in ("mail_templates", "sms_templates", "server_actions"):
                for values in content[kind].values():
                    for key in ("name", "subject", "body_html", "body"):
                        if key in values:
                            texts.add(values[key]["en_US"])
        untranslated = [
            text
            for text in texts
            if Template._translate_builtin_text(text, "es_DO") == text
        ]
        self.assertFalse(untranslated)

    def test_r70_r74_names_es(self):
        """R70, R74: the built-in templates and the categories in Spanish."""
        self.assertEqual(
            self.quiet_contacts.with_context(lang="es_DO").name,
            "Recuperar contactos inactivos",
        )
        self.assertEqual(
            self.quotation.with_context(lang="es_DO").name,
            "Seguimiento de presupuestos",
        )
        self.assertTrue(self.new_lead.with_context(lang="es_DO").description)
        self.assertNotEqual(
            self.new_lead.with_context(lang="es_DO").description,
            self.new_lead.with_context(lang="en_US").description,
        )
        description = (
            self.env["automation.template"]
            .with_context(lang="es_DO")
            .fields_get(["category"], ["selection"])["category"]
        )
        self.assertEqual(
            dict(description["selection"]),
            {
                "leads": "Iniciativas",
                "contacts": "Contactos",
                "customers": "Clientes",
                "other": "Otros",
            },
        )
