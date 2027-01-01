# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The day screen's JSON API and uploads (spec section R). They run as the
technician and never read orders with ``sudo`` (R39); the work is done by
``fsm.day.api``. The page itself, its service worker and the session call are
in ``day_screen.py``."""

from odoo import http
from odoo.http import request

from ..models.fsm_day_api import MAX_BLOB_BYTES

APP_PATH = "/mi-dia"


class FsmDayController(http.Controller):
    def _fsm_day_api(self):
        return request.env["fsm.day.api"]

    def _fsm_day_user_agent(self):
        return request.httprequest.user_agent.string or ""

    @http.route(f"{APP_PATH}/api/day", type="jsonrpc", auth="user")
    def fsm_day_api_day(self, device_id=None, **kwargs):
        return self._fsm_day_api().fsm_day_day(
            device_id=device_id, user_agent=self._fsm_day_user_agent()
        )

    @http.route(f"{APP_PATH}/api/products", type="jsonrpc", auth="user")
    def fsm_day_api_products(self, **kwargs):
        return self._fsm_day_api().fsm_day_products()

    @http.route(f"{APP_PATH}/api/sync", type="jsonrpc", auth="user")
    def fsm_day_api_sync(self, **params):
        return self._fsm_day_api().fsm_day_sync(
            params, user_agent=self._fsm_day_user_agent()
        )

    @http.route(
        f"{APP_PATH}/api/blob",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
    )
    def fsm_day_api_blob(self, **form):
        """A photo or a signature, alone in its request (R83), with
        Community's CSRF token."""
        upload = form.pop("file", None)
        content_length = request.httprequest.content_length or 0
        raw = None
        if upload is not None and hasattr(upload, "read"):
            form.setdefault("filename", upload.filename or "")
            # R87: a request over the limit is refused without keeping its
            # file.
            if content_length <= MAX_BLOB_BYTES:
                raw = upload.read()
        form.pop("csrf_token", None)
        result = self._fsm_day_api().fsm_day_blob(
            form,
            raw,
            content_length=content_length,
            user_agent=self._fsm_day_user_agent(),
        )
        return request.make_json_response(result)
