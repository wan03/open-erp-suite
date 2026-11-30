# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import http
from odoo.http import request

from odoo.addons.web.controllers.binary import Binary

PRODUCT_IMAGE_FIELDS = {
    "image_1920",
    "image_1024",
    "image_512",
    "image_256",
    "image_128",
}
PRODUCT_MODELS = {
    "product.template",
    "product.product",
    "product.image",
    "product.public.category",
}
WEBSITE_IMAGE_FIELDS = {"logo", "favicon"}
PUBLIC_CACHE_CONTROL = f"public, max-age={http.STATIC_CACHE_LONG}, immutable"


class WebsiteSaleSeoBinary(Binary):
    # pylint: disable=redefined-builtin
    @http.route()
    def content_image(
        self,
        xmlid=None,
        model="ir.attachment",
        id=None,  # noqa: A002
        field="raw",
        filename_field="name",
        filename=None,
        mimetype=None,
        unique=False,
        download=False,
        width=0,
        height=0,
        crop=False,
        access_token=None,
        nocache=False,
    ):
        response = super().content_image(
            xmlid=xmlid,
            model=model,
            id=id,
            field=field,
            filename_field=filename_field,
            filename=filename,
            mimetype=mimetype,
            unique=unique,
            download=download,
            width=width,
            height=height,
            crop=crop,
            access_token=access_token,
            nocache=nocache,
        )
        if (
            unique
            and not xmlid
            and not nocache
            and response.status_code in (200, 304)
            and self._website_sale_seo_is_shared_image(model, id, field)
        ):
            response.headers["Cache-Control"] = PUBLIC_CACHE_CONTROL
        return response

    def _website_sale_seo_is_shared_image(self, model, record_id, field):
        """Whether a shared cache may keep this image (R60, R61).

        True only for the website's public user, and for an image field of a
        published shop record of the current website, or the current website's
        logo or favicon.
        """
        if request.session.uid or not record_id:
            return False
        website = request.env["website"].sudo().get_current_website()
        if not website or request.env.user != website.user_id:
            return False
        try:
            record_id = int(record_id)
        except (TypeError, ValueError):
            return False
        if model == "website":
            return field in WEBSITE_IMAGE_FIELDS and record_id == website.id
        if model not in PRODUCT_MODELS or field not in PRODUCT_IMAGE_FIELDS:
            return False
        record = request.env[model].sudo().browse(record_id).exists()
        if not record:
            return False
        if model == "product.public.category":
            return record.can_access_from_current_website()
        if model == "product.product":
            templates = record.product_tmpl_id
        elif model == "product.image":
            templates = (
                record.product_tmpl_id | record.product_variant_id.product_tmpl_id
            )
        else:
            templates = record
        return any(
            template.is_published and template.can_access_from_current_website()
            for template in templates
        )
