# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "language_model_provider_ollama"


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Section 1: every user-visible string of the module has a Spanish
    translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider", MODULE], ["es_ES"], overwrite=True
        )
        cls.es = cls.env(context=dict(cls.env.context, lang="es_ES"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation, none fuzzy,
        and the POT and es.po have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})
        self.assertGreater(len(pot), 5)

    def test_r70_labels(self):
        """R70: the kind and the extra fields, in Spanish."""
        Provider = self.es["language.model.provider"]
        kinds = dict(Provider._fields["kind"]._description_selection(self.es))
        self.assertEqual(kinds["ollama"], "Ollama (servidor propio)")
        labels = Provider.fields_get(
            ["ollama_num_ctx", "ollama_keep_alive"], ["string"]
        )
        self.assertEqual(
            labels["ollama_num_ctx"]["string"], "Tamaño de contexto (tokens)"
        )
        self.assertEqual(
            labels["ollama_keep_alive"]["string"],
            "Mantener el modelo cargado (por ejemplo 5m)",
        )
