# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.http import request

IN_STOCK = "https://schema.org/InStock"
OUT_OF_STOCK = "https://schema.org/OutOfStock"


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _to_markup_data(self, website):
        """Complete the Offer for merchant listings (R51)."""
        markup_data = super()._to_markup_data(website)
        offer = markup_data.get("offers")
        if offer:
            self._website_sale_seo_complete_offer(
                offer, website, markup_data.get("url")
            )
        return markup_data

    def _website_sale_seo_complete_offer(self, offer, website, url):
        """Add url, itemCondition, availability and priceValidUntil to ``offer``.

        An availability already set (by ``website_sale_stock``, for example) is
        kept.
        """
        self.ensure_one()
        if url:
            offer["url"] = url
        offer["itemCondition"] = website._get_shop_item_condition_url()
        if not offer.get("availability"):
            offer["availability"] = (
                IN_STOCK if self._is_add_to_cart_allowed() else OUT_OF_STOCK
            )
        valid_until = self._website_sale_seo_price_valid_until(website)
        if valid_until:
            offer["priceValidUntil"] = valid_until

    def _website_sale_seo_price_valid_until(self, website):
        """End date (YYYY-MM-DD) of the pricelist rule giving the price, if any.

        TODO(issue #72, question 2): the spec does not say in which time zone the
        rule's end is read; this uses its UTC date, as R54 does for sitemap dates.
        """
        pricelist = request.pricelist if request else None
        if not pricelist:
            return None
        rule_id = pricelist._get_product_rule(
            self, quantity=1, currency=website.currency_id
        )
        if not rule_id:
            return None
        rule = self.env["product.pricelist.item"].sudo().browse(rule_id)
        return rule.date_end.date().isoformat() if rule.date_end else None
