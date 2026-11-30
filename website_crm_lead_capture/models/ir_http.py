# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
import logging
from urllib.parse import urlsplit

from odoo import models
from odoo.http import request

from ..const import (
    FORM_PAGE_SIZE,
    HONEYPOT_FAKE_ID,
    HONEYPOT_FIELD,
    PARAM_FORM_PAGE,
    WEBSITE_FORM_ROUTE,
)

_logger = logging.getLogger(__name__)


def form_page_from_request(params):
    """R73: the path of the page the form was sent from, without its query
    string: the hidden field filled by the form script, else the Referer."""
    page = params.get(PARAM_FORM_PAGE)
    if not page or not isinstance(page, str):
        page = request.httprequest.referrer or ""
    path = urlsplit(page).path if page else ""
    return path[:FORM_PAGE_SIZE]


def _log_safe(value, size=128):
    return str(value or "")[:size].replace("\n", " ").replace("\r", " ")


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _dispatch(cls, endpoint):
        """R79, R80: a website form submission with a filled honeypot is
        dropped here, before the captcha check of the route and before the
        form controller: no record, no email, a success-shaped answer."""
        if request.params.get(HONEYPOT_FIELD) and WEBSITE_FORM_ROUTE in (
            endpoint.routing.get("routes") or ()
        ):
            _logger.info(
                "Website form honeypot filled: dropped a submission to model %s "
                "from page %s",
                _log_safe(request.params.get("model_name")),
                _log_safe(form_page_from_request(request.params)),
            )
            # The same kind of answer as Community's form controller.
            return request.make_response(json.dumps({"id": HONEYPOT_FAKE_ID}))
        return super()._dispatch(endpoint)
