# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """R2: the module ships Spanish, used by es_DO."""

    def test_r2_spanish(self):
        """R2: the section title, a business type, a returns option and the
        refusal message are in Spanish for es_DO."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["website_seo_structured_data"], ["es_DO"], overwrite=True
        )
        env_es = self.env(context={"lang": "es_DO"})
        website_model = env_es["website"]
        types = dict(
            website_model._fields["seo_business_type"]._description_selection(env_es)
        )
        self.assertEqual(types["Store"], "Tienda")
        returns = dict(
            website_model._fields["seo_return_policy"]._description_selection(env_es)
        )
        self.assertEqual(returns["not_permitted"], "Sin devoluciones")
        self.assertEqual(
            env_es._("Closing time must be after opening time."),
            "La hora de cierre debe ser posterior a la de apertura.",
        )
        arch = env_es.ref(
            "website_seo_structured_data.res_config_settings_view_form"
        ).arch
        self.assertIn("Datos del negocio para buscadores", arch)

    def test_r2_es_po_complete(self):
        """R2: every term of the module's POT has a Spanish translation in
        es.po, none fuzzy (issue #147)."""
        # PoFileReader merges the module's POT into the PO file.
        po = PoFileReader(file_path("website_seo_structured_data/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_issue_158_terms(self):
        """Issue #158: "Opening hours" is "Horario de atención" and "Display
        Name" is "Nombre mostrado"."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["website_seo_structured_data"], ["es_DO"], overwrite=True
        )
        env_es = self.env(context={"lang": "es_DO"})
        field = env_es["website"].fields_get(["seo_opening_hours_ids"], ["string"])
        self.assertEqual(
            field["seo_opening_hours_ids"]["string"], "Horario de atención"
        )
        self.assertEqual(
            env_es._("Opening hours of %(website)s", website="Demo"),
            "Horario de atención de Demo",
        )
        po = PoFileReader(file_path("website_seo_structured_data/i18n/es.po")).pofile
        self.assertEqual(po.find("Display Name").msgstr, "Nombre mostrado")
        self.assertFalse([entry.msgid for entry in po if "apertura de" in entry.msgstr])
