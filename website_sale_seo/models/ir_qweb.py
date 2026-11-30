# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class IrQweb(models.AbstractModel):
    _inherit = "ir.qweb"

    def _post_processing_att(self, tagName, atts):
        """Add the attributes the image widget asked for (see ir_qweb_fields.py).

        They are added before Community's post-processing, which only sets
        ``loading="lazy"`` when no ``loading`` is given.
        """
        extra = self.env.context.get("website_sale_seo_img_atts")
        if extra and tagName == "img" and not atts.get("data-no-post-process"):
            atts = dict(atts, **extra)
        return super()._post_processing_att(tagName, atts)
