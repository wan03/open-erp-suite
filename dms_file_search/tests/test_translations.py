# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import ContentSearchCase


@tagged("post_install", "-at_install")
class TestTranslations(ContentSearchCase):
    """Issue #300: every user-visible string of the module is in Spanish."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["dms_file_search"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's own POT has a Spanish translation in
        es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("dms_file_search/i18n/es.po")).pofile
        pot = PoFileReader(file_path("dms_file_search/i18n/dms_file_search.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_labels_in_spanish(self):
        """The search field, the states and the filters read in Spanish."""
        File = self.env["dms.file"].with_context(lang="es_DO")
        description = File.fields_get(
            ["content_search", "index_state", "content_excerpt"],
            ["string", "selection"],
        )
        self.assertEqual(description["content_search"]["string"], "Texto del archivo")
        self.assertEqual(description["content_excerpt"]["string"], "Extracto")
        self.assertEqual(
            dict(description["index_state"]["selection"]),
            {"indexed": "Indexado", "not_indexed": "Sin indexar"},
        )
        # The search field shows the field's label (above); the filters
        # carry their own.
        arch = File.get_view(view_type="search")["arch"]
        for label in (
            'string="Indexados"',
            'string="Sin indexar"',
            'string="Incluir los no indexados"',
        ):
            self.assertIn(label, arch)
        arch = File.get_view(view_type="form")["arch"]
        self.assertIn('string="Volver a leer el texto"', arch)
        arch = File.get_view(view_type="kanban")["arch"]
        self.assertIn("Sin indexar", arch)
