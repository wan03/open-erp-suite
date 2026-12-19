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
        elif not xmlid and self._website_sale_seo_must_stay_private(model, id, field):
            # Community marks a response public on its own when the visitor is
            # the public user, whatever the record. R61 keeps these private, the
            # way Community marks any response it does not share.
            response.cache_control.pop("public", None)
            response.cache_control.private = True
        return response

    def _website_sale_seo_is_listed_image(self, model, field):
        """Whether the URL names one of the image fields that R60 lists."""
        if model == "website":
            return field in WEBSITE_IMAGE_FIELDS
        return model in PRODUCT_MODELS and field in PRODUCT_IMAGE_FIELDS

    def _website_sale_seo_is_public_visitor(self, website):
        """Whether the visitor is the website's public user (R60, condition 2)."""
        return (
            not request.session.uid
            and bool(website)
            and request.env.user == website.user_id
        )

    def _website_sale_seo_is_shown(self, model, record, website):
        """Whether the shop record is published on the current website.

        :param record: an existing record of ``model``, read as superuser.
        """
        if model == "website":
            return record == website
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

    def _website_sale_seo_must_stay_private(self, model, record_id, field):
        """Whether R61 keeps the response private, whatever Community sends.

        True for a listed image field (R60) asked by a logged-in user, or of an
        unpublished record or of another website's record. Every other response,
        including one for a record that does not exist, keeps Community's headers.
        """
        if not record_id or not self._website_sale_seo_is_listed_image(model, field):
            return False
        # TODO(question 1 in the PR): a URL with an access_token is shared on
        # purpose and Community marks it public; R61 does not say whether it
        # overrides that, so those responses keep Community's headers.
        if request.httprequest.args.get("access_token"):
            return False
        try:
            record_id = int(record_id)
        except (TypeError, ValueError):
            return False
        record = request.env[model].sudo().browse(record_id).exists()
        if not record:
            return False
        website = request.env["website"].sudo().get_current_website()
        if not self._website_sale_seo_is_public_visitor(website):
            return True
        return not self._website_sale_seo_is_shown(model, record, website)

    def _website_sale_seo_is_shared_image(self, model, record_id, field):
        """Whether a shared cache may keep this image (R60, R61).

        True only for the website's public user, and for an image field of a
        published shop record of the current website, or the current website's
        logo or favicon.
        """
        if not record_id or not self._website_sale_seo_is_listed_image(model, field):
            return False
        website = request.env["website"].sudo().get_current_website()
        if not self._website_sale_seo_is_public_visitor(website):
            return False
        try:
            record_id = int(record_id)
        except (TypeError, ValueError):
            return False
        record = request.env[model].sudo().browse(record_id).exists()
        return bool(record) and self._website_sale_seo_is_shown(model, record, website)
