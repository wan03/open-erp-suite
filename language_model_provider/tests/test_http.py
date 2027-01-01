# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The HTTP helpers that provider modules use (R11, R17, R73, R94), with a fake
``requests`` (R3): no network."""

from unittest.mock import patch

import requests

from odoo.tests import tagged

from ..tools.request import (
    LanguageModelError,
    error_from_http_status,
    sanitize_error_code,
)
from .common import LanguageModelCommon

REQUESTS = "odoo.addons.language_model_provider.models.language_model_provider.requests"


class FakeResponse:
    def __init__(self, status_code, body=None, text=None):
        self.status_code = status_code
        self._body = body
        self.text = text if text is not None else ""

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


@tagged("post_install", "-at_install")
class TestHttpHelpers(LanguageModelCommon):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.answers = []
        self.provider = self.env["language.model.provider"].create(
            {
                "name": "Servicio",
                "kind": "fake",
                "model_name": "m",
                "base_url": "https://llm.ejemplo.test/v1/",
                "api_key": "sk-prueba-123",
                "timeout": 42,
            }
        )

    def _request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if not self.answers:
            raise AssertionError(f"Unexpected HTTP call: {method} {url}")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def _send(self, path="chat", payload=None):
        with patch(f"{REQUESTS}.request", side_effect=self._request):
            return self.provider._http_send("POST", path, payload, {"X": "1"})

    def test_url_timeout_redirects(self):
        """R11, R71: one ``/`` between address and path, the provider's
        timeout, never following redirects."""
        self.answers.append(FakeResponse(200, {"ok": True}))
        response = self._send("/chat/completions", {"a": 1})
        self.assertEqual(self.provider._http_json(response), {"ok": True})
        method, url, kwargs = self.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(url, "https://llm.ejemplo.test/v1/chat/completions")
        self.assertEqual(kwargs["timeout"], 42)
        self.assertIs(kwargs["allow_redirects"], False)
        self.assertEqual(kwargs["json"], {"a": 1})
        self.assertEqual(kwargs["headers"], {"X": "1"})

    def test_statuses(self):
        """R17: HTTP statuses to error kinds; the provider's text is never
        kept."""
        cases = (
            (302, "config", "redirect"),
            (400, "config", "bad_request"),
            (401, "auth", None),
            (403, "auth", None),
            (404, "config", "model_not_found"),
            (413, "config", "too_large"),
            (422, "config", "bad_request"),
            (429, "busy", None),
            (500, "server", None),
            (502, "server", None),
            (503, "busy", None),
        )
        for status, kind, detail in cases:
            with self.subTest(status=status):
                self.answers.append(
                    FakeResponse(status, {"error": "secreto sk-prueba-123"})
                )
                with self.assertRaises(LanguageModelError) as caught:
                    self._send()
                error = caught.exception
                self.assertEqual((error.kind, error.detail), (kind, detail))
                self.assertEqual(error.http_status, status)
                self.assertNotIn("secreto", str(error))
                self.assertNotIn("sk-prueba", error.user_message(self.env))
        self.assertEqual(len(self.calls), len(cases))

    def test_transport_errors(self):
        """R73: timeouts and connection errors."""
        self.answers.append(requests.exceptions.ReadTimeout("lento"))
        with self.assertRaises(LanguageModelError) as caught:
            self._send()
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertEqual(caught.exception.params["seconds"], 42)
        self.answers.append(requests.exceptions.ConnectionError("rechazada"))
        with self.assertRaises(LanguageModelError) as caught:
            self._send()
        self.assertEqual(caught.exception.kind, "unreachable")
        self.answers.append(requests.exceptions.SSLError("tls"))
        with self.assertRaises(LanguageModelError) as caught:
            self._send()
        self.assertEqual(caught.exception.kind, "unreachable")

    def test_bad_json(self):
        """R17: a body that is not a JSON object is ``bad_response``."""
        for response in (FakeResponse(200, None, "no es json"), FakeResponse(200, [1])):
            with self.assertRaises(LanguageModelError) as caught:
                self.provider._http_json(response)
            self.assertEqual(caught.exception.kind, "bad_response")

    def test_address_checked_before_sending(self):
        """R11: the address rules run again before every call."""
        self.env.cr.execute(
            "UPDATE language_model_provider SET base_url = %s WHERE id = %s",
            ("http://llm.ejemplo.test/v1", self.provider.id),
        )
        self.provider.invalidate_recordset()
        with self.assertRaises(LanguageModelError) as caught:
            self._send()
        self.assertEqual(caught.exception.kind, "config")
        self.assertEqual(self.calls, [])

    def test_error_codes(self):
        """R17: error codes are sanitised; other values are dropped."""
        self.assertEqual(sanitize_error_code("invalid_api_key"), "invalid_api_key")
        self.assertEqual(sanitize_error_code("bad code!<x>"), "badcodex")
        self.assertEqual(sanitize_error_code("a" * 100), "a" * 64)
        self.assertIsNone(sanitize_error_code(42))
        self.assertIsNone(sanitize_error_code("!!!"))
        error = error_from_http_status(429, "slow_down")
        self.assertEqual((error.kind, error.error_code), ("busy", "slow_down"))
