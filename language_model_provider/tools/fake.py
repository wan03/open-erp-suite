# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The fake model of spec crm_lead_suggestion R4, for automated tests only.

Providers of kind ``fake`` answer from the queue of the active
:class:`FakeLanguageModel`. Tests use it through the context manager
``fake_language_model()`` of ``tests/common.py``; outside tests the kind cannot
be created or called (``language.model.provider``).
"""

from .request import LanguageModelError

_ACTIVE = []


def active_fake():
    """The fake model of the innermost ``fake_language_model()`` block."""
    return _ACTIVE[-1] if _ACTIVE else None


def push(fake):
    _ACTIVE.append(fake)


def pop(fake):
    if fake in _ACTIVE:
        _ACTIVE.remove(fake)


class FakeLanguageModel:
    """A queue of answers and errors, and the list of requests received."""

    def __init__(self):
        self.queue = []
        self.requests = []
        self.connection_tests = 0
        self.unexpected = []

    def answer(
        self,
        text,
        input_tokens=None,
        output_tokens=None,
        finish_reason="stop",
        tool_call=False,
    ):
        """Queue one answer."""
        self.queue.append(
            (
                "answer",
                {
                    "text": text,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "finish_reason": finish_reason,
                    "tool_call": tool_call,
                },
            )
        )

    def fail(self, kind, http_status=None, error_code=None):
        """Queue one error of a kind of R17."""
        detail = None
        if kind == "config":
            detail = {404: "model_not_found", 413: "too_large"}.get(
                http_status, "redirect" if http_status and http_status < 400 else None
            ) or ("bad_request" if http_status else None)
        self.queue.append(
            (
                "fail",
                {
                    "kind": kind,
                    "detail": detail,
                    "http_status": http_status,
                    "error_code": error_code,
                },
            )
        )

    def _next(self, what):
        if not self.queue:
            self.unexpected.append(what)
            raise AssertionError(
                f"The fake language model received {what} with an empty queue."
            )
        item_type, values = self.queue.pop(0)
        if item_type == "fail":
            raise LanguageModelError(
                values["kind"],
                detail=values["detail"],
                http_status=values["http_status"],
                error_code=values["error_code"],
            )
        return dict(values)

    def receive(self, request):
        """Answer one request (called by ``_send_fake``)."""
        self.requests.append(request)
        return self._next("a request")

    def test_connection(self):
        """Answer one connection test (called by ``_test_connection_fake``)."""
        self.connection_tests += 1
        return self._next("a connection test")
