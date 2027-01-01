# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The page shell of the day screen, its service worker and the session call
(spec R42, R79, R89, R99, R100, and the server half of test 48)."""

import json
import re
from urllib.parse import parse_qs, urlsplit

from odoo.tests import HttpCase, new_test_user, tagged

CONFIG_LINE = re.compile(r"const CONFIG = (\{.*?\});\n")
BOOT_ATTRIBUTE = re.compile(r'data-fsm-day-boot="([^"]*)"')


@tagged("post_install", "-at_install")
class TestDayScreenPage(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tech = new_test_user(
            cls.env,
            login="tecnica_pagina",
            name="Técnica de prueba",
            groups="base.group_user",
        )

    def _boot(self, response):
        match = BOOT_ATTRIBUTE.search(response.text)
        self.assertTrue(match, "the page carries its boot data")
        raw = match.group(1)
        for entity, char in (
            ("&quot;", '"'),
            ("&#34;", '"'),
            ("&lt;", "<"),
            ("&gt;", ">"),
            ("&#39;", "'"),
            ("&amp;", "&"),
        ):
            raw = raw.replace(entity, char)
        return json.loads(raw)

    def _sw_config(self, response):
        match = CONFIG_LINE.search(response.text)
        self.assertTrue(match, "the service worker carries its configuration")
        return json.loads(match.group(1))

    def test_signed_out_goes_to_sign_in_and_back(self):
        """R42: /mi-dia needs a signed-in user and comes back to /mi-dia."""
        response = self.url_open("/mi-dia", allow_redirects=False)
        self.assertIn(response.status_code, (301, 302, 303))
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, "/web/login")
        # Community adds an empty query ("/mi-dia?"): the page all the same.
        (back,) = parse_qs(location.query)["redirect"]
        self.assertEqual(urlsplit(back).path, "/mi-dia")
        self.assertFalse(urlsplit(back).query)

    def test_page_shell(self):
        """R42, R99, R100: the page links the scoped manifest, is never stored
        by the browser's HTTP cache, and carries the service worker and the
        Spanish texts of the screen."""
        self.authenticate("tecnica_pagina", "tecnica_pagina")
        response = self.url_open("/mi-dia")
        self.assertEqual(response.status_code, 200)
        self.assertIn('<html lang="es"', response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        manifest = re.search(r'<link rel="manifest" href="([^"]+)"', response.text)
        self.assertTrue(manifest)
        url = urlsplit(manifest.group(1).replace("&amp;", "&"))
        self.assertEqual(url.path, "/web/manifest.scoped_app_manifest")
        query = parse_qs(url.query)
        self.assertEqual(query["app_id"], ["fieldservice_worker_day"])
        self.assertEqual(query["path"], ["/mi-dia"])
        boot = self._boot(response)
        self.assertEqual(boot["service_worker"], "/mi-dia/sw.js")
        self.assertEqual(boot["scope"], "/mi-dia")
        self.assertEqual(boot["shell_version"], response.headers["X-Fsm-Day-Shell"])
        self.assertEqual(boot["catalogue"]["Today"], "Hoy")
        self.assertEqual(boot["catalogue"]["Send now"], "Enviar ahora")
        # Nothing of the user is in the shell: the service worker keeps it
        # for every user of the phone (R99).
        self.assertNotIn("Técnica de prueba", response.text)
        self.assertNotIn("tecnica_pagina", response.text)
        self.assertNotIn("csrf_token", response.text)

    def test_the_same_shell_for_every_user(self):
        """R99: two users get the same page, so a kept copy is never another
        user's."""
        new_test_user(
            self.env, login="tecnico_dos", name="Técnico dos", groups="base.group_user"
        )
        self.authenticate("tecnica_pagina", "tecnica_pagina")
        first = self.url_open("/mi-dia")
        self.authenticate("tecnico_dos", "tecnico_dos")
        second = self.url_open("/mi-dia")
        self.assertEqual(self._boot(first), self._boot(second))

    def test_service_worker(self):
        """Test 48 (server half), R99: the service worker may control /mi-dia,
        keeps the page and its bundle, and never the API."""
        response = self.url_open("/mi-dia/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Service-Worker-Allowed"], "/mi-dia")
        self.assertIn("javascript", response.headers["Content-Type"])
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        config = self._sw_config(response)
        self.assertEqual(config["cache"][0], "/mi-dia")
        bundle = config["cache"][1:]
        self.assertTrue(bundle)
        self.assertTrue(all(url.startswith("/web/assets/") for url in bundle), bundle)
        self.assertTrue(any(url.endswith(".js") for url in bundle), bundle)
        self.assertTrue(any(url.endswith(".css") for url in bundle), bundle)
        self.assertFalse([url for url in config["cache"] if "/mi-dia/api" in url])
        self.assertIn('"/mi-dia/api/"', response.text)
        self.authenticate("tecnica_pagina", "tecnica_pagina")
        page = self.url_open("/mi-dia")
        self.assertEqual(config["version"], page.headers["X-Fsm-Day-Shell"])
        for url in bundle:
            self.assertIn(url, page.text)

    def test_page_styles_compile(self):
        """The page's own bundle compiles: no style error shown on the phone."""
        response = self.url_open("/mi-dia/sw.js")
        css = [
            url for url in self._sw_config(response)["cache"] if url.endswith(".css")
        ]
        self.assertTrue(css)
        for url in css:
            text = self.url_open(url).text
            self.assertNotIn("A css error occured", text)
            self.assertIn(".o_fsm_day_bottom_bar", text)

    def test_session(self):
        """R79, R89: the page learns who is signed in, and a closed session
        answers as one."""
        self.authenticate("tecnica_pagina", "tecnica_pagina")
        result = self.make_jsonrpc_request("/mi-dia/session", {})
        self.assertEqual(result["uid"], self.tech.id)
        self.assertEqual(result["db"], self.env.cr.dbname)
        self.assertTrue(result["csrf_token"])
        self.logout()
        response = self.url_open(
            "/mi-dia/session",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )
        error = response.json()["error"]
        self.assertEqual(error["code"], 100)
        self.assertEqual(error["data"]["name"], "odoo.http.SessionExpiredException")
