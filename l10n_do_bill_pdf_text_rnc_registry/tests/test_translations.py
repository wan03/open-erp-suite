import polib

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import TranslationModuleReader

from odoo.addons.l10n_do_bill_pdf_text.tests.common import BillReadingCommon

MODULE = "l10n_do_bill_pdf_text_rnc_registry"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSpanish(BillReadingCommon):
    """The issue's rule and the spec's texts tables: every user-visible string
    has its Spanish translation."""

    def test_every_term_has_spanish(self):
        """Every term of the module's own template (i18n/*.pot) is translated in
        es.po, and the template lists every term the module exports. The
        export is compared with the template, not with everything Odoo exports:
        other installed modules add fields to the models we inherit."""
        po = polib.pofile(file_path(f"{MODULE}/i18n/es.po"))
        spanish = {entry.msgid: entry.msgstr for entry in po}
        template = polib.pofile(file_path(f"{MODULE}/i18n/{MODULE}.pot"))
        ours = {entry.msgid for entry in template}
        missing = sorted(source for source in ours if not spanish.get(source))
        self.assertEqual(missing, [], "template terms without a Spanish translation")
        foreign = {
            field.string
            for model in self.env.registry.values()
            for field in model._fields.values()
            if field._modules and MODULE not in field._modules
        }
        exported = {
            source
            for module, _type, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, modules=[MODULE])
            )
            if module == MODULE and source.strip()
        }
        unlisted = sorted(exported - ours - foreign)
        self.assertEqual(unlisted, [], "terms missing from the template")

    def test_action_in_spanish(self):
        """Texts, action (R30): «Crear proveedor desde el registro»."""
        self.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )
        arch = (
            self.env["account.move"]
            .with_context(lang="es_DO")
            .get_view(view_type="form")["arch"]
        )
        self.assertIn('string="Crear proveedor desde el registro"', arch)
