# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.http import request

from odoo.addons.website_crm.controllers import website_form

from ..const import (
    PARAM_CONSENT,
    PARAM_CONSENT_LIST,
    PARAM_CONSENT_TEXT,
    PARAM_UTM,
    PRIVATE_PARAMS,
    PRIVATE_VALUES_KEY,
)
from ..models.ir_http import form_page_from_request


class WebsiteForm(website_form.WebsiteForm):
    def extract_data(self, model_sudo, values):
        """Keep our private parameters out of the record values and of the
        "Other Information" text, and hand them to insert_record() for leads.

        Community's signature check runs before this, on the full submission,
        so the signed consent list is still checked (R70)."""
        public_values = {k: v for k, v in values.items() if k not in PRIVATE_PARAMS}
        data = super().extract_data(model_sudo, public_values)
        if model_sudo.model == "crm.lead":
            data["record"][PRIVATE_VALUES_KEY] = self._lead_capture_private_values(
                values
            )
        return data

    def _lead_capture_private_values(self, values):
        def text(name):
            value = values.get(name)
            return value.strip() if isinstance(value, str) else ""

        consent_list = text(PARAM_CONSENT_LIST)
        return {
            "form_page": form_page_from_request(values),
            "utm": {field: text(param) for field, param in PARAM_UTM.items()},
            "consent": bool(text(PARAM_CONSENT)),
            "consent_text": text(PARAM_CONSENT_TEXT),
            "consent_list_id": int(consent_list) if consent_list.isdigit() else False,
            "utm_cookies": self._lead_capture_utm_cookies(),
            "utm_cookies_refused": self._lead_capture_utm_cookies_refused(),
        }

    def _lead_capture_utm_cookies(self):
        """R72.1: Community's UTM cookies, only when the visitor accepted
        optional cookies. Returns the utm.mixin fields they would fill."""
        if not request.env["ir.http"]._is_allowed_cookie("optional"):
            return {}
        cookies = {}
        for _param, field, cookie in request.env["utm.mixin"].tracking_fields():
            if request.cookies.get(cookie):
                cookies[field] = request.cookies[cookie]
        return cookies

    def _lead_capture_utm_cookies_refused(self):
        """UTM cookies sent although the visitor did not accept optional
        cookies: Community's medium default may come from them."""
        if request.env["ir.http"]._is_allowed_cookie("optional"):
            return False
        return any(
            request.cookies.get(cookie)
            for _param, _field, cookie in request.env["utm.mixin"].tracking_fields()
        )

    def insert_record(self, request, model_sudo, values, custom, meta=None):
        private = values.pop(PRIVATE_VALUES_KEY, None)
        if model_sudo.model != "crm.lead" or private is None:
            return super().insert_record(request, model_sudo, values, custom, meta=meta)
        Lead = request.env["crm.lead"].sudo()
        values, utm_note = Lead._lead_capture_prepare_values(values, private)
        record_id = super().insert_record(
            request, model_sudo, values, custom, meta=meta
        )
        if record_id:
            lead = Lead.browse(record_id)
            lead._lead_capture_after_create(
                private, utm_note, request.website, request.env.lang
            )
        return record_id
