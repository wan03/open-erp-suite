# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSettings(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref("website.default_website")

    def test_r51_r56_settings_per_website(self):
        """R51, R56: item condition and images loaded first are set per website."""
        other = self.env["website"].create({"name": "Otra Tienda"})
        self.assertEqual(other.shop_item_condition, "new")
        self.assertEqual(other.shop_images_loaded_first, 4)
        settings = self.env["res.config.settings"].create(
            {
                "website_id": self.website.id,
                "shop_item_condition": "refurbished",
                "shop_images_loaded_first": 6,
            }
        )
        settings.execute()
        self.assertEqual(self.website.shop_item_condition, "refurbished")
        self.assertEqual(self.website.shop_images_loaded_first, 6)
        self.assertEqual(other.shop_item_condition, "new")
        self.assertEqual(other.shop_images_loaded_first, 4)

    def test_r56_settings_view(self):
        """R56: the settings form shows both settings."""
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        self.assertIn('name="shop_item_condition"', arch)
        self.assertIn('name="shop_images_loaded_first"', arch)

    def test_r63_no_assets(self):
        """R63: the module adds nothing to any asset bundle."""
        self.assertFalse(get_manifest("website_sale_seo").get("assets"))

    def test_r2_spanish_translation(self):
        """R2: the module's labels are translated to Spanish."""
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"]._load_module_terms(["website_sale_seo"], ["es_ES"])
        field = self.env["ir.model.fields"]._get("website", "shop_images_loaded_first")
        self.assertEqual(
            field.with_context(lang="es_ES").field_description,
            "Imágenes cargadas primero",
        )
        selection = dict(
            self.env["website"]
            .with_context(lang="es_ES")
            ._fields["shop_item_condition"]
            ._description_selection(self.env(context={"lang": "es_ES"}))
        )
        self.assertEqual(selection["refurbished"], "Reacondicionado")
