# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models

# Widths of the image fields offered in a srcset (R59).
SRCSET_FIELDS = (("image_256", 256), ("image_512", 512), ("image_1024", 1024))


class IrQwebFieldImage(models.AbstractModel):
    """Image widget option ``website_sale_seo``, a dict with any of:

    ``loading``
        value of the ``loading`` attribute (R56, R57, R58);
    ``fetchpriority``
        value of the ``fetchpriority`` attribute (R56, R57);
    ``srcset``
        true to add a srcset of ``image_256``, ``image_512`` and ``image_1024``,
        with the same ``unique`` value as ``src`` (R59);
    ``sizes``
        value of the ``sizes`` attribute (R59).
    """

    _inherit = "ir.qweb.field.image"

    @api.model
    def record_to_html(self, record, field_name, options):
        seo = options.get("website_sale_seo")
        if not seo or options.get("qweb_img_raw_data"):
            return super().record_to_html(record, field_name, options)
        atts = {}
        if seo.get("loading"):
            atts["loading"] = seo["loading"]
        if seo.get("fetchpriority"):
            atts["fetchpriority"] = seo["fetchpriority"]
        if seo.get("srcset"):
            candidates = []
            for srcset_field, width in SRCSET_FIELDS:
                src, _zoom = self._get_src_urls(
                    record, field_name, dict(options, preview_image=srcset_field)
                )
                candidates.append(f"{src} {width}w")
            atts["srcset"] = ", ".join(candidates)
            if seo.get("sizes"):
                atts["sizes"] = seo["sizes"]
        return super(
            IrQwebFieldImage, self.with_context(website_sale_seo_img_atts=atts)
        ).record_to_html(record, field_name, options)
