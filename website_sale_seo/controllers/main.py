# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json

from odoo import http
from odoo.http import request
from odoo.tools.json import scriptsafe as json_scriptsafe

from odoo.addons.website.controllers.main import Website
from odoo.addons.website_sale.controllers.main import WebsiteSale

from ..models.website import SITEMAP_CONTEXT_KEY


class WebsiteSaleSeo(WebsiteSale):
    @http.route()
    def shop(
        self,
        page=0,
        category=None,
        search="",
        min_price=0.0,
        max_price=0.0,
        tags="",
        **post,
    ):
        response = super().shop(
            page=page,
            category=category,
            search=search,
            min_price=min_price,
            max_price=max_price,
            tags=tags,
            **post,
        )
        qcontext = getattr(response, "qcontext", None)
        if qcontext and qcontext.get("bins") and qcontext.get("layout_mode") == "grid":
            qcontext["website_sale_seo_grid_image"] = self._website_sale_seo_grid_image(
                qcontext["bins"], qcontext.get("ppr") or 4
            )
        return response

    def _website_sale_seo_grid_image(self, bins, ppr):
        """Return a function giving the image widget options of a grid product.

        The first N products in page order load eagerly, the first one with a high
        fetch priority (R56). Every grid image gets a srcset and sizes (R59). The
        template only calls the function outside edit mode (R64).
        """
        eager_count = request.website.shop_images_loaded_first
        ranks = {}
        for row in bins:
            for cell in row:
                if cell and cell["product"].id not in ranks:
                    ranks[cell["product"].id] = len(ranks)

        def grid_image(product, size_x):
            rank = ranks.get(product.id)
            width = min(max(size_x or 1, 1), ppr)
            responsive = {
                "srcset": True,
                "sizes": f"(min-width: 992px) calc(100vw * {width} / {ppr}), 50vw",
            }
            primary = dict(responsive)
            if rank is not None and rank < eager_count:
                primary["loading"] = "eager"
                if rank == 0:
                    primary["fetchpriority"] = "high"
            return {
                "primary": {"preview_image": "image_512", "website_sale_seo": primary},
                "secondary": {
                    "preview_image": "image_512",
                    "website_sale_seo": responsive,
                },
            }

        return grid_image

    def _prepare_product_values(self, product, category, **kwargs):
        """Drop the product block that R52 empties; keep the breadcrumb."""
        values = super()._prepare_product_values(product, category, **kwargs)
        markup = values.get("product_markup_data")
        if markup:
            blocks = [block for block in json.loads(markup) if block]
            values["product_markup_data"] = (
                json_scriptsafe.dumps(blocks, indent=2) if blocks else False
            )
        return values


class WebsiteSeoSitemap(Website):
    @http.route()
    def sitemap_xml_index(self, **kwargs):
        """Mark the page enumeration as being for the sitemap (R54, R55)."""
        request.website = request.website.with_context(**{SITEMAP_CONTEXT_KEY: True})
        return super().sitemap_xml_index(**kwargs)
