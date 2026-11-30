# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged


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
