# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Issue #309: every user-visible string of the module is in Spanish."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["dms_field"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's own POT has a Spanish translation in
        es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("dms_field/i18n/es.po")).pofile
        pot = PoFileReader(file_path("dms_field/i18n/dms_field.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_labels_in_spanish(self):
        """The contact's tab, the template menu and its fields read in
        Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        arch = env["res.partner"].get_view(
            env.ref("base.view_partner_form").id, "form"
        )["arch"]
        self.assertIn('string="Documentos"', arch)
        self.assertEqual(
            env.ref("dms_field.menu_dms_field_template").name,
            "Plantillas de directorios de registros",
        )
        description = env["dms.field.template"].fields_get(
            ["directory_format_name", "user_field_id"], ["string"]
        )
        self.assertEqual(
            description["directory_format_name"]["string"],
            "Formato del nombre del directorio",
        )
        self.assertEqual(description["user_field_id"]["string"], "Campo de usuario")

    def test_folder_name_fields_in_spanish(self):
        """Issue #328: the fields that remember the name a folder was given
        from its record read in Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        description = env["dms.directory"].fields_get(
            ["dms_field_name", "dms_field_record_name"], ["string", "help"]
        )
        self.assertEqual(
            description["dms_field_name"]["string"],
            "Nombre dado a partir del registro",
        )
        self.assertEqual(
            description["dms_field_record_name"]["string"],
            "Nombre del registro de origen",
        )
        for field in description.values():
            self.assertIn("carpeta", field["help"])
