# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Public pages: guessed, wrong and forwarded links, what a signer receives,
headers, and what the signer saw (I1): tests 3 (token), 31, 48-52."""

import json

from odoo.tests import HttpCase, freeze_time, tagged

from .common import SEND_AT, UA, SignWorkflowCommon

NOT_VALID = "Este enlace no es válido. Revise que copió el enlace completo del correo."


class PublicCommon(SignWorkflowCommon, HttpCase):
    def get(self, url, **kwargs):
        # Redirects are followed: Odoo sends a logged-in user whose language is
        # not the default one to the language-prefixed URL first.
        headers = dict(kwargs.pop("headers", {}), **{"User-Agent": UA})
        return self.url_open(url, headers=headers, **kwargs)

    def rpc(self, url, **params):
        payload = {"jsonrpc": "2.0", "method": "call", "id": 1, "params": params}
        return self.url_open(
            url,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json", "User-Agent": UA},
            allow_redirects=False,
        )

    def page_url(self, signer, token=None, route="document"):
        return f"/sign_oca/{route}/{signer.id}/{token or signer.access_token}"

    def assert_not_valid(self, response):
        self.assertEqual(response.status_code, 404)
        self.assertIn(NOT_VALID, response.text)


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestPublic(PublicCommon):
    def test_03_legacy_request_needs_the_token(self):
        """R2, R97 (test 3): a request sent before installation still refuses a
        wrong token."""
        q2 = self.make_q2()
        for signer in q2.signer_ids:
            signer._portal_ensure_token()
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sign_oca_request SET workflow_enabled = FALSE, state = '0_sent' "
            "WHERE id = %s",
            [q2.id],
        )
        self.env.invalidate_all()
        p1 = self.signer(q2, self.p1)
        self.assert_not_valid(self.get(self.page_url(p1, "wrong")))
        self.assertEqual(self.get(self.page_url(p1)).status_code, 200)

    def test_31_what_the_signer_saw(self):
        """R58 (test 31): one `viewed` event per signer per 10 minutes, with the
        fingerprint of the bytes served; the first is the receipt time."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        url = self.page_url(p1, route="content")
        for _i in range(3):
            response = self.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, self.pdf0)
        viewed = self.events(q1, "viewed")
        self.assertEqual(len(viewed), 1)
        self.assertEqual(viewed.doc_sha256, self.h0)
        self.assertEqual(viewed.signer_key, "S1")
        self.assertEqual(viewed.ip, "127.0.0.1")
        self.assertEqual(viewed.user_agent, UA)
        self.assertEqual(str(p1.first_viewed_on), SEND_AT)
        with freeze_time("2027-03-01 13:11:00"):
            self.get(url)
        self.assertEqual(len(self.events(q1, "viewed")), 2)
        self.assertEqual(str(p1.first_viewed_on), SEND_AT)

    def test_48_unknown_links_and_guessing(self):
        """R94, R95 (test 48): wrong token and unknown id give the same 404; 20
        failures from one address in 10 minutes give 429 for 10 minutes."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        wrong = self.get(self.page_url(p1, "wrong"))
        self.assert_not_valid(wrong)
        unknown = self.get("/sign_oca/document/999999/x")
        self.assert_not_valid(unknown)
        self.assertEqual(wrong.text, unknown.text)
        for _i in range(18):
            self.get(self.page_url(p1, "wrong"))
        blocked = self.get(self.page_url(p1))
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Demasiados intentos. Inténtelo más tarde.", blocked.text)
        info = self.rpc(self.page_url(p1, route="info"))
        self.assertEqual(info.status_code, 429)
        with freeze_time("2027-03-01 13:10:01"):
            self.assertEqual(self.get(self.page_url(p1)).status_code, 200)
        throttles = self.env["sign.oca.workflow.throttle"].sudo().search([])
        self.assertTrue(throttles)
        self.assertNotIn("127.0.0.1", throttles.mapped("ip_digest"))

    def test_49_logged_in_users_need_the_token(self):
        """R97 (test 49): a user who can read the signer still needs the token;
        the signer's own user does not."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.authenticate("u1_ana", "u1_ana")
        self.assert_not_valid(self.get(self.page_url(p1, "wrong")))
        items = self.items_for(p1)
        response = self.rpc(self.page_url(p1, "wrong", route="sign"), items=items)
        self.assertEqual(response.status_code, 404)
        p1.invalidate_recordset()
        self.assertFalse(p1.signed_on)
        self.authenticate("u4_pedro", "u4_pedro")
        response = self.get(self.page_url(p1, "wrong"))
        self.assertEqual(response.status_code, 200)

    def test_51_what_a_signer_page_receives(self):
        """R99 (test 51): no other signer's data and no value filled by others."""
        q2 = self.make_q2()
        self.send(q2)
        self.sign_by_method(self.signer(q2, self.p1))
        p3 = self.signer(q2, self.p3)
        response = self.rpc(self.page_url(p3, route="info"))
        self.assertEqual(response.status_code, 200)
        result = response.json()["result"]
        self.assertEqual(result["partner"]["email"], "t*****o@example.com")
        self.assertEqual(result["partner"]["name"], "Testigo Ficticio")
        self.assertNotIn("phone", result["partner"])
        for item in result["items"].values():
            if item["role_id"] == p3.role_id.id:
                self.assertIn("value", item)
                self.assertFalse(item["value"])
            else:
                self.assertNotIn("value", item)
                self.assertNotIn("default_value", item)
        text = response.text
        for secret in (
            "Cliente Ficticio",
            "cliente@example.com",
            "Gerente Ficticio",
            "gerente@example.com",
            "809",
            "data:image/png",
        ):
            self.assertNotIn(secret, text)

    def test_52_headers(self):
        """R100 (test 52): no caching, no referrer, no indexing on signer routes."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        responses = [
            self.get(self.page_url(p1)),
            self.get(self.page_url(p1, route="content")),
            self.rpc(self.page_url(p1, route="info")),
            self.get(self.page_url(p1, "wrong")),
            self.rpc(self.page_url(p1, "wrong", route="sign"), items={}),
        ]
        for response in responses:
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")
            self.assertEqual(response.headers.get("Referrer-Policy"), "no-referrer")
            self.assertEqual(response.headers.get("X-Robots-Tag"), "noindex, nofollow")

    def test_r96_sign_route_answers_errors_as_data(self):
        """R51: a refused signature answers the reason, not a server error."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        p1 = self.prepare_signer(p1)
        response = self.rpc(self.page_url(p1, route="sign"), items={})
        self.assertEqual(response.status_code, 200)
        result = response.json()["result"]
        self.assertTrue(result.get("error"))
        p1.invalidate_recordset()
        self.assertFalse(p1.signed_on)
