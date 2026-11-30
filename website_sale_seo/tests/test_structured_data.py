# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime
from unittest.mock import patch

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.website_sale.tests.common import MockRequest

from .common import WebsiteSaleSeoCase

SCHEMA = "https://schema.org/"


@tagged("post_install", "-at_install")
class TestStructuredData(WebsiteSaleSeoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.show_line_subtotals_tax_selection = "tax_included"

    def test_r50_no_organization_block(self):
        """R50, test 32: no page carries website_sale's minimal Organization block."""
        for url in ("/shop", "/", self.p1.website_url):
            tree = self.get_tree(url)
            self.assertFalse(self.blocks_of_type(tree, "Organization"), url)

    def test_r51_offer_properties(self):
        """R51, test 33: the Offer gains url, itemCondition and availability."""
        block = self.product_block(self.p1)
        self.assertEqual(block["@type"], "Product")
        offer = block["offers"]
        self.assertTrue(offer["url"].startswith("http"))
        self.assertTrue(offer["url"].endswith(self.p1.product_variant_id.website_url))
        self.assertEqual(offer["itemCondition"], SCHEMA + "NewCondition")
        self.assertEqual(offer["availability"], SCHEMA + "InStock")
        self.assertNotIn("priceValidUntil", offer)

    def test_r51_item_condition_setting(self):
        """R51, test 33: the website's item condition is used in the Offer."""
        self.assertEqual(self.website.shop_item_condition, "new")
        self.website.shop_item_condition = "used"
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["itemCondition"], SCHEMA + "UsedCondition")
        self.website.shop_item_condition = "refurbished"
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["itemCondition"], SCHEMA + "RefurbishedCondition")

    def test_r51_price_valid_until(self):
        """R51, test 33: a pricelist rule with an end date gives priceValidUntil."""
        # R51: the rule's end is read in the company's time zone.
        self.website.company_id.partner_id.sudo().write({"tz": "America/Santo_Domingo"})
        self.env.ref("base.group_user").implied_ids += self.env.ref(
            "product.group_product_pricelist"
        )
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "Precios W1",
                "currency_id": self.currency.id,
                "website_id": self.website.id,
                "selectable": True,
                "sequence": 1,
                "item_ids": [
                    Command.create(
                        {
                            "applied_on": "1_product",
                            "product_tmpl_id": self.p1.id,
                            "compute_price": "fixed",
                            "fixed_price": 900.0,
                            "date_end": datetime(2027, 1, 31, 23, 59, 59),
                        }
                    )
                ],
            }
        )
        self.env["product.pricelist"].search(
            [("id", "!=", pricelist.id), ("website_id", "in", (False, self.website.id))]
        ).write({"sequence": 50})
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["price"], 1062.0)
        self.assertEqual(offer["priceValidUntil"], "2027-01-31")
        # The end is read in the company's time zone: 23:59 on 31 January in Santo
        # Domingo (UTC-4) is stored as 03:59 on 1 February UTC.
        pricelist.item_ids.date_end = datetime(2027, 2, 1, 3, 59, 59)
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["priceValidUntil"], "2027-01-31")
        # A rule without an end date gives no priceValidUntil.
        pricelist.item_ids.date_end = False
        offer = self.product_block(self.p1)["offers"]
        self.assertNotIn("priceValidUntil", offer)

    def test_r51_out_of_stock_when_not_sellable(self):
        """R51: availability is OutOfStock when the product cannot go in the cart."""
        product_model = self.registry["product.product"]
        with patch.object(product_model, "_is_add_to_cart_allowed", lambda self: False):
            offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["availability"], SCHEMA + "OutOfStock")

    def test_r51_existing_availability_is_kept(self):
        """R51, test 34 (rule only): an availability set by another module is kept.

        website_sale_stock is not a dependency, so its own override is not loaded
        here; this checks the rule the module applies on an Offer that already has
        an availability.
        """
        variant = self.p1.product_variant_id
        offer = {
            "@type": "Offer",
            "price": 1180.0,
            "availability": SCHEMA + "OutOfStock",
        }
        with MockRequest(self.env, website=self.website):
            variant._website_sale_seo_complete_offer(offer, self.website, SCHEMA + "x")
        self.assertEqual(offer["availability"], SCHEMA + "OutOfStock")

    def test_r51_product_group_variants(self):
        """R51: each hasVariant entry of a ProductGroup gets the Offer properties."""
        self.env.ref("base.group_user").implied_ids += self.env.ref(
            "product.group_product_variant"
        )
        attribute = self.env["product.attribute"].create(
            {
                "name": "Color",
                "create_variant": "always",
                "value_ids": [
                    Command.create({"name": "Rojo"}),
                    Command.create({"name": "Azul"}),
                ],
            }
        )
        self.p1.attribute_line_ids = [
            Command.create(
                {
                    "attribute_id": attribute.id,
                    "value_ids": [Command.set(attribute.value_ids.ids)],
                }
            )
        ]
        block = self.product_block(self.p1)
        self.assertEqual(block["@type"], "ProductGroup")
        self.assertEqual(len(block["hasVariant"]), 2)
        urls = set()
        for entry in block["hasVariant"]:
            offer = entry["offers"]
            self.assertEqual(offer["url"], entry["url"])
            urls.add(offer["url"])
            self.assertEqual(offer["itemCondition"], SCHEMA + "NewCondition")
            self.assertEqual(offer["availability"], SCHEMA + "InStock")
        self.assertEqual(len(urls), 2)

    def test_r52_zero_price(self):
        """R52, test 35: no offers at price 0, and no Product block without rating."""
        tree = self.get_tree(self.p3.website_url)
        self.assertFalse(self.blocks_of_type(tree, "Product", "ProductGroup"))
        self.assertEqual(len(self.blocks_of_type(tree, "BreadcrumbList")), 1)
        # With a rating, the Product block comes back, without offers.
        self.env.ref("website_sale.product_comment").active = True
        self.env["rating.rating"].create(
            {
                "res_model_id": self.env["ir.model"]._get_id("product.template"),
                "res_id": self.p3.id,
                "rating": 5,
                "consumed": True,
                "partner_id": self.env.user.partner_id.id,
            }
        )
        self.assertEqual(self.p3.rating_count, 1)
        tree = self.get_tree(self.p3.website_url)
        blocks = self.blocks_of_type(tree, "Product")
        self.assertEqual(len(blocks), 1)
        self.assertNotIn("offers", blocks[0])
        self.assertIn("aggregateRating", blocks[0])
        self.assertEqual(len(self.blocks_of_type(tree, "BreadcrumbList")), 1)

    def test_r52_zero_price_without_category(self):
        """R52: with no category and no offer, the page has no structured data."""
        self.p3.public_categ_ids = [Command.clear()]
        tree = self.get_tree(self.p3.website_url)
        self.assertFalse(tree.xpath('//script[@type="application/ld+json"]'))

    def test_r53_price_follows_tax_display(self):
        """R53, test 2: with tax included, offers.price includes the 18% tax."""
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["price"], 1180.0)
        self.assertEqual(offer["priceCurrency"], self.currency.name)
        self.website.show_line_subtotals_tax_selection = "tax_excluded"
        offer = self.product_block(self.p1)["offers"]
        self.assertEqual(offer["price"], 1000.0)
