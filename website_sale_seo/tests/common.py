# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Shared fictional data for the tests of website_sale_seo.

The data follows the acceptance tests of specs/website_storefront.md: website W1
"Tienda Ejemplo" with a logo, P1 "Silla Ejemplo" at 1,000.00 with an 18% ITBIS sale
tax, P2 "Mesa Grande" and P3 "Consulta" at 0.00. Images are generated here.
"""

import base64
import io
import json

from lxml import html
from PIL import Image

from odoo.fields import Command
from odoo.tests import HttpCase, tagged


def make_png(color, size=(64, 64)):
    """Return a generated PNG image, base64-encoded."""
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue())


@tagged("post_install", "-at_install")
class WebsiteSaleSeoCase(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref("website.default_website")
        cls.company = cls.website.company_id
        cls.website.write(
            {
                "name": "Tienda Ejemplo",
                "logo": make_png((10, 80, 160)),
                "shop_ppr": 4,
            }
        )
        cls.currency = cls.website.currency_id
        cls.tax_18 = cls.env["account.tax"].create(
            {
                "name": "ITBIS 18% (test)",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "price_include_override": "tax_excluded",
                "company_id": cls.company.id,
            }
        )
        cls.category = cls.env["product.public.category"].create({"name": "Muebles"})
        cls.p1 = cls.env["product.template"].create(
            {
                "name": "Silla Ejemplo",
                "list_price": 1000.0,
                "taxes_id": [Command.set(cls.tax_18.ids)],
                "default_code": "SE-1",
                "is_published": True,
                "image_1920": make_png((200, 30, 30)),
                "public_categ_ids": [Command.set(cls.category.ids)],
                "website_sequence": 1,
            }
        )
        cls.p2 = cls.env["product.template"].create(
            {
                "name": "Mesa Grande",
                "list_price": 300000.0,
                "taxes_id": [Command.set(cls.tax_18.ids)],
                "is_published": True,
                "image_1920": make_png((30, 200, 30)),
                "public_categ_ids": [Command.set(cls.category.ids)],
                "website_sequence": 2,
            }
        )
        cls.p3 = cls.env["product.template"].create(
            {
                "name": "Consulta",
                "type": "service",
                "list_price": 0.0,
                "taxes_id": [Command.clear()],
                "is_published": True,
                "public_categ_ids": [Command.set(cls.category.ids)],
                "website_sequence": 3,
            }
        )

    # Helpers

    def get_tree(self, url):
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200, url)
        return html.fromstring(response.content)

    def ld_blocks(self, tree):
        return [
            json.loads(node.text_content())
            for node in tree.xpath('//script[@type="application/ld+json"]')
        ]

    def blocks_of_type(self, tree, *types):
        found = []
        for block in self.ld_blocks(tree):
            for item in block if isinstance(block, list) else [block]:
                if item.get("@type") in types:
                    found.append(item)
        return found

    def product_block(self, product):
        tree = self.get_tree(product.website_url)
        blocks = self.blocks_of_type(tree, "Product", "ProductGroup")
        self.assertLessEqual(len(blocks), 1)
        return blocks[0] if blocks else None
