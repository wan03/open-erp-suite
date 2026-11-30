# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

ITEM_CONDITIONS = {
    "new": "https://schema.org/NewCondition",
    "used": "https://schema.org/UsedCondition",
    "refurbished": "https://schema.org/RefurbishedCondition",
}
IMAGES_LOADED_FIRST_MAX = 12

# Context key set by the /sitemap.xml route only (R54, R55).
SITEMAP_CONTEXT_KEY = "website_sale_seo_sitemap"
# Sitemap entries that are not HTML pages (R55).
SITEMAP_SKIP_RE = re.compile(r"^/website/info$|^/blog/[^/]+/feed$")
PRODUCT_LOC_RE = re.compile(r"^/shop/([^/]+)$")
CATEGORY_LOC_RE = re.compile(r"^/shop/category/([^/]+)$")


class Website(models.Model):
    _inherit = "website"

    shop_item_condition = fields.Selection(
        selection=[
            ("new", "New"),
            ("used", "Used"),
            ("refurbished", "Refurbished"),
        ],
        string="Item condition",
        default="new",
        required=True,
        help="Condition of the products sold on this website, as given to search "
        "engines in each product's offer.",
    )
    shop_images_loaded_first = fields.Integer(
        string="Images loaded first",
        default=4,
        help="Number of product images at the top of the shop grid that the browser "
        "loads at once instead of waiting until they scroll into view (0 to 12).",
    )

    @api.constrains("shop_images_loaded_first")
    def _check_shop_images_loaded_first(self):
        for website in self:
            if not 0 <= website.shop_images_loaded_first <= IMAGES_LOADED_FIRST_MAX:
                raise ValidationError(
                    self.env._("Images loaded first must be between 0 and 12.")
                )

    def _get_shop_item_condition_url(self):
        self.ensure_one()
        return ITEM_CONDITIONS[self.shop_item_condition or "new"]

    # Sitemap (R54, R55)

    def _enumerate_pages(self, query_string=None, force=False):
        pages = super()._enumerate_pages(query_string=query_string, force=force)
        if not self.env.context.get(SITEMAP_CONTEXT_KEY):
            yield from pages
            return
        lastmods = {}
        for page in pages:
            loc = page.get("loc") or ""
            if SITEMAP_SKIP_RE.match(loc):
                continue
            if not page.get("lastmod"):
                lastmod = self._website_sale_seo_sitemap_lastmod(loc, lastmods)
                if lastmod:
                    page = dict(page, lastmod=lastmod)
            yield page

    def _website_sale_seo_sitemap_lastmod(self, loc, lastmods):
        """Return the lastmod date of a product or category sitemap entry, or None.

        ``lastmods`` caches, per model, the dates of all records the website lists,
        so that the whole sitemap costs one query per model.
        """
        for regex, model in (
            (CATEGORY_LOC_RE, "product.public.category"),
            (PRODUCT_LOC_RE, "product.template"),
        ):
            match = regex.match(loc)
            if not match:
                continue
            record_id = self.env["ir.http"]._unslug(match.group(1))[1]
            if not record_id:
                return None
            if model not in lastmods:
                lastmods[model] = (
                    self._website_sale_seo_category_dates()
                    if model == "product.public.category"
                    else self._website_sale_seo_product_dates()
                )
            return lastmods[model].get(record_id)
        return None

    def _website_sale_seo_product_dates(self):
        """Dates (UTC) of the latest write on each listed template or its variants."""
        templates = self.env["product.template"].search(self.sale_product_domain())
        dates = {
            template.id: template.write_date
            for template in templates.sudo().with_context(prefetch_fields=False)
        }
        variant_dates = (
            self.env["product.product"]
            .sudo()
            ._read_group(
                [("product_tmpl_id", "in", templates.ids)],
                ["product_tmpl_id"],
                ["write_date:max"],
            )
        )
        for template, write_date in variant_dates:
            if write_date and write_date > dates[template.id]:
                dates[template.id] = write_date
        return {key: value.date() for key, value in dates.items() if value}

    def _website_sale_seo_category_dates(self):
        categories = self.env["product.public.category"].search(self.website_domain())
        return {
            category.id: category.write_date.date()
            for category in categories.sudo()
            if category.write_date
        }
