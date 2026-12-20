# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _to_markup_data(self, website):
        """Leave out zero-price offers, and the whole block if nothing is left (R52).

        Returns an empty dict when no Product or ProductGroup block must be
        rendered; the product page controller then drops it.
        """
        markup_data = super()._to_markup_data(website)
        if markup_data.get("@type") == "ProductGroup":
            variants = markup_data.get("hasVariant") or []
            for entry in variants:
                self._website_sale_seo_drop_zero_offer(entry, website)
            if not any(
                entry.get("offers") or entry.get("aggregateRating")
                for entry in variants
            ):
                return {}
            return markup_data
        self._website_sale_seo_drop_zero_offer(markup_data, website)
        if not (markup_data.get("offers") or markup_data.get("aggregateRating")):
            return {}
        return markup_data

    def _website_sale_seo_drop_zero_offer(self, markup_data, website):
        offer = markup_data.get("offers")
        if offer is not None and website.currency_id.is_zero(offer.get("price") or 0.0):
            del markup_data["offers"]
