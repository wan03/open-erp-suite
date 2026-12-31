# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""A fake HTTP server for the tests (spec crm_lead_suggestion R3): no network.

It replaces ``requests.Session.request``, through which every call of
``requests`` goes, records each call (method, URL, headers, JSON body, timeout,
allow_redirects) and answers from queues of made-up answers, one queue per
method and URL. A call nobody queued an answer for fails the test, and so does
an answer still queued when the block ends. Calls to ``127.0.0.1``, which only
the test framework makes (the test's own web server, and the browser it drives in
tours), pass through; the fake services use other host names.
"""

import json
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

import requests
from requests.structures import CaseInsensitiveDict

from odoo.tests.common import HOST

_ORIGINAL_REQUEST = requests.sessions.Session.request


class FakeHttpServer:
    def __init__(self):
        self.calls = []
        self.unexpected = []
        self._queues = {}

    def add(self, method, url, status=200, body=None, text=None, headers=None):
        """Queue one answer to ``method url``: ``body`` is sent as JSON, ``text``
        as it is."""
        if text is None:
            text = "" if body is None else json.dumps(body)
        self._queues.setdefault((method.upper(), url), []).append(
            ("answer", status, text, headers or {})
        )

    def add_error(self, method, url, exception):
        """Queue one transport error (a ``requests`` exception) for ``method url``."""
        self._queues.setdefault((method.upper(), url), []).append(
            ("raise", exception, None, None)
        )

    @property
    def pending(self):
        return [key for key, queue in self._queues.items() if queue]

    def _handle(self, session, method=None, url=None, **kwargs):
        parts = urlsplit(url or "")
        if parts.hostname == HOST:
            return _ORIGINAL_REQUEST(session, method, url, **kwargs)
        call = {
            "method": (method or "").upper(),
            "url": url,
            "headers": dict(kwargs.get("headers") or {}),
            "json": kwargs.get("json"),
            "data": kwargs.get("data"),
            "params": kwargs.get("params"),
            "timeout": kwargs.get("timeout"),
            "allow_redirects": kwargs.get("allow_redirects", True),
        }
        self.calls.append(call)
        queue = self._queues.get((call["method"], url))
        if not queue:
            self.unexpected.append(f"{call['method']} {url}")
            raise AssertionError(f"Unexpected HTTP call: {call['method']} {url}")
        item = queue.pop(0)
        if item[0] == "raise":
            raise item[1]
        _kind, status, text, headers = item
        response = requests.Response()
        response.status_code = status
        response._content = text.encode()
        response.encoding = "utf-8"
        response.headers = CaseInsensitiveDict(headers)
        response.url = url
        return response


@contextmanager
def fake_http_server():
    """Patch ``requests`` for the block and yield the :class:`FakeHttpServer`."""
    server = FakeHttpServer()

    def handler(session, method=None, url=None, **kwargs):
        return server._handle(session, method=method, url=url, **kwargs)

    with patch.object(requests.sessions.Session, "request", handler):
        yield server
    if server.unexpected:
        raise AssertionError(f"Unexpected HTTP calls: {server.unexpected}")
    if server.pending:
        raise AssertionError(f"HTTP answers never asked for: {server.pending}")
