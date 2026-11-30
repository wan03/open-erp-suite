# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models

from odoo.addons.website.models.ir_http import get_request_website


class IrQweb(models.AbstractModel):
    _inherit = "ir.qweb"

    def _post_processing_att(self, tagName, atts):
        """Add the attributes the image widget asked for (see ir_qweb_fields.py).

        They are added before Community's post-processing, which only sets
        ``loading="lazy"`` when no ``loading`` is given. When that processing moves
        ``src`` to the website's CDN, the ``srcset`` URLs follow it.
        """
        extra = self.env.context.get("website_sale_seo_img_atts")
        if not extra or tagName != "img" or atts.get("data-no-post-process"):
            return super()._post_processing_att(tagName, atts)
        atts = dict(atts, **extra)
        src = atts.get("src")
        atts = super()._post_processing_att(tagName, atts)
        website = get_request_website()
        if (
            atts.get("srcset")
            and atts.get("src") != src
            and website
            and website.cdn_activated
        ):
            candidates = []
            for candidate in atts["srcset"].split(", "):
                url, width = candidate.rsplit(" ", 1)
                candidates.append(f"{website.get_cdn_url(url)} {width}")
            atts["srcset"] = ", ".join(candidates)
        return atts
