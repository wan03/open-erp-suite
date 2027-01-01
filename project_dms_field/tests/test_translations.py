# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Issue #323: every user-visible string of the module is in Spanish."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["project_dms_field"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's own POT has a Spanish translation in
        es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("project_dms_field/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("project_dms_field/i18n/project_dms_field.pot")
        ).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_tab_in_spanish(self):
        """The project's documents tab reads in Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        arch = env["project.project"].get_view(
            env.ref("project.edit_project").id, "form"
        )["arch"]
        self.assertIn('name="dms_documents"', arch)
        self.assertIn('string="Documentos"', arch)
