# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The phone page of the technician's day: its shell, its service worker and the
identity the page needs before it can open its device store (spec R42, R79, R99,
R100).

The JSON API under /mi-dia/api/ (spec section R) is not in this file.
"""

import hashlib
import json
from urllib.parse import urlencode

from odoo import http
from odoo.http import request
from odoo.modules import Manifest
from odoo.tools.misc import file_open
from odoo.tools.translate import code_translations

MODULE = "fieldservice_worker_day"
PAGE_PATH = "/mi-dia"
SW_PATH = "/mi-dia/sw.js"
BUNDLE = "fieldservice_worker_day.assets_day_screen"
# R3 and section 1: the day screen is shown in Spanish whatever the user's
# language when no translation exists. The page is the same for every user (it
# is cached by the service worker, R99), so it carries the Spanish catalogue.
SCREEN_LANG = "es_DO"
APP_NAME = "Mi jornada"
SHELL_HEADER = "X-Fsm-Day-Shell"


def day_screen_catalogue():
    """The Spanish texts of the day screen, {English source: Spanish}."""
    messages = code_translations.get_web_translations(MODULE, SCREEN_LANG)["messages"]
    return {message["id"]: message["string"] for message in messages}


def manifest_url():
    """R100: Community's scoped manifest for the page (C2)."""
    query = urlencode({"app_id": MODULE, "path": PAGE_PATH, "app_name": APP_NAME})
    return f"/web/manifest.scoped_app_manifest?{query}"


class DayScreenController(http.Controller):
    def _app_version(self):
        return Manifest.for_addon(MODULE)["version"]

    def _bundle_urls(self):
        """The URLs of the page's asset bundle (CSS first, then JS)."""
        return [
            url
            for url in request.env["ir.qweb"]._get_asset_links(BUNDLE)
            if url and url.startswith("/")
        ]

    def _shell_version(self, catalogue):
        """Changes whenever the page, its bundle or its texts change, so that a
        new service worker is installed (R99)."""
        digest = hashlib.sha256()
        with file_open(f"{MODULE}/static/src/service_worker/day_sw.js", "rb") as sw:
            digest.update(sw.read())
        digest.update(self._app_version().encode())
        digest.update(json.dumps(self._bundle_urls()).encode())
        digest.update(json.dumps(catalogue, sort_keys=True).encode())
        return digest.hexdigest()[:16]

    @http.route(PAGE_PATH, type="http", auth="user", methods=["GET"], readonly=True)
    def day_screen_page(self, **kwargs):
        """R42: the page shell. It holds no session or user data (R99): the
        user, the orders and the CSRF token come from JSON calls."""
        catalogue = day_screen_catalogue()
        values = {
            "bundle": BUNDLE,
            "manifest_url": manifest_url(),
            "loading": catalogue.get("Loading…", "Loading…"),
            "boot": {
                "app_version": self._app_version(),
                "shell_version": self._shell_version(catalogue),
                "service_worker": SW_PATH,
                "scope": PAGE_PATH,
                "catalogue": catalogue,
            },
        }
        response = request.render("fieldservice_worker_day.day_screen_page", values)
        response.headers[SHELL_HEADER] = values["boot"]["shell_version"]
        response.headers["Cache-Control"] = "no-store"
        return response

    @http.route(SW_PATH, type="http", auth="public", methods=["GET"], readonly=True)
    def day_screen_service_worker(self, **kwargs):
        """R99: the service worker, with scope /mi-dia. It keeps the page and
        its bundle, and nothing under /mi-dia/api/."""
        catalogue = day_screen_catalogue()
        config = {
            "version": self._shell_version(catalogue),
            "page": PAGE_PATH,
            "cache": [PAGE_PATH, *self._bundle_urls()],
            "shell_header": SHELL_HEADER,
        }
        with file_open(f"{MODULE}/static/src/service_worker/day_sw.js", "r") as sw:
            source = sw.read()
        body = source.replace(
            "/* FSM_DAY_SW_CONFIG */ {}", json.dumps(config, sort_keys=True)
        )
        return request.make_response(
            body,
            headers=[
                ("Content-Type", "text/javascript; charset=utf-8"),
                ("Service-Worker-Allowed", PAGE_PATH),
                ("Cache-Control", "no-cache"),
            ],
        )

    @http.route(
        "/mi-dia/session", type="jsonrpc", auth="user", methods=["POST"], readonly=True
    )
    def day_screen_session(self):
        """R79, R89: who is signed in on this phone, and the CSRF token the
        photo and signature uploads need. Not cached by the service worker."""
        return {
            "db": request.db,
            "uid": request.env.uid,
            "csrf_token": request.csrf_token(),
        }
