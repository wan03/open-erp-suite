# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Value objects of the provider interface (spec crm_lead_suggestion R12, R17).

Features build a :class:`LanguageModelRequest`, give it to
``provider._generate(request)`` and get a :class:`LanguageModelResult` back, or a
:class:`LanguageModelError` whose ``user_message(env)`` is the text to show.
"""

import dataclasses
import math
import re

from odoo.tools.misc import format_time

SCHEMA_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
ERROR_CODE_STRIP_RE = re.compile(r"[^A-Za-z0-9_.-]")

# R17: the kinds of error, in the order of the spec's table.
ERROR_KINDS = (
    "timeout",
    "unreachable",
    "auth",
    "busy",
    "server",
    "config",
    "bad_response",
    "truncated",
    "tool_call",
    "refused",
    "filtered",
    "paused",
    "budget",
    "not_allowed",
)

# R18: the kinds that count as a failure of the service.
FAILURE_KINDS = ("timeout", "unreachable", "busy", "server")

# R17: the fixed texts of %(detail)s, by code. Never the provider's own words.
CONFIG_DETAILS = (
    "model_not_found",
    "bad_request",
    "too_large",
    "redirect",
    "kind_unavailable",
)

# R52: what a monthly limit is about.
BUDGET_WHATS = ("requests", "user_requests", "cost")


def sanitize_error_code(code):
    """R17: keep only ``[A-Za-z0-9_.-]``, at most 64 characters, of a provider's
    error code. Anything that is not a string gives None."""
    if not isinstance(code, str):
        return None
    return ERROR_CODE_STRIP_RE.sub("", code)[:64] or None


def estimate_tokens(text):
    """R15: one token for every four characters, rounded up."""
    return math.ceil(len(text or "") / 4)


@dataclasses.dataclass(frozen=True)
class LanguageModelRequest:
    """One call to a provider (R12, R13): a system text and a user text, and what
    the log needs to know about them. Never carries tools, files or user ids."""

    purpose: str
    res_model: str | None
    res_id: int | None
    system_text: str
    user_text: str
    json_schema: dict | None = None
    schema_name: str = "answer"
    fields_sent: tuple[str, ...] = ()
    message_count: int = 0
    masked: bool = False
    # R50: the input hash a feature computed (R136); empty means "hash the texts".
    request_hash: str | None = None

    def __post_init__(self):
        if not self.purpose:
            raise ValueError("A language model request needs a purpose.")
        if not isinstance(self.system_text, str) or not isinstance(self.user_text, str):
            raise TypeError("The system and user texts must be strings.")
        if not SCHEMA_NAME_RE.match(self.schema_name or ""):
            raise ValueError("The schema name must match [a-zA-Z0-9_-]{1,64}.")
        if not isinstance(self.fields_sent, tuple):
            object.__setattr__(self, "fields_sent", tuple(self.fields_sent))

    @property
    def chars(self):
        """R50 ``chars_sent``: length of the two texts."""
        return len(self.system_text) + len(self.user_text)

    @property
    def estimated_input_tokens(self):
        """R15, R52: ``ceil(len(system_text + user_text) / 4)``."""
        return math.ceil(self.chars / 4)


@dataclasses.dataclass(frozen=True)
class LanguageModelResult:
    """What ``_generate`` gives back after a successful call (R12 step 7)."""

    text: str
    input_tokens: int
    output_tokens: int
    tokens_estimated: bool
    finish_reason: str
    log: object


class LanguageModelError(Exception):
    """An error of one of the kinds of R17.

    ``detail`` is a code of :data:`CONFIG_DETAILS` (for ``config``) or of
    :data:`BUDGET_WHATS` (for ``budget``); the texts shown are our own, never the
    provider's. ``params`` fill the message: ``seconds``, ``provider``, ``status``,
    ``until`` (UTC datetime), ``user`` and ``company``.
    """

    def __init__(
        self,
        kind,
        detail=None,
        http_status=None,
        error_code=None,
        log=None,
        **params,
    ):
        if kind not in ERROR_KINDS:
            raise ValueError(f"Unknown language model error kind: {kind}")
        self.kind = kind
        self.detail = detail
        self.http_status = http_status
        self.error_code = sanitize_error_code(error_code)
        self.log = log
        self.params = params
        super().__init__(kind)

    def __str__(self):
        # Our own words only: never a key, a provider's text or what was sent.
        parts = [f"language model error: {self.kind}"]
        if self.detail:
            parts.append(f"detail={self.detail}")
        if self.http_status:
            parts.append(f"http_status={self.http_status}")
        if self.error_code:
            parts.append(f"error_code={self.error_code}")
        return ", ".join(parts)

    def _detail_text(self, env):
        texts = {
            "model_not_found": env._("the service did not find the model"),
            "bad_request": env._("the request is not valid"),
            "too_large": env._("the request is too large"),
            "redirect": env._("the service answered with a redirect"),
            "kind_unavailable": env._("provider kind not available"),
        }
        return texts.get(self.detail) or texts["bad_request"]

    def _what_text(self, env):
        if self.detail == "user_requests":
            return env._("requests of %(user)s", user=self.params.get("user") or "")
        if self.detail == "cost":
            return env._("spending")
        return env._("requests")

    def _time_text(self, env):
        until = self.params.get("until")
        if not until:
            return ""
        return format_time(env, until, tz=env.user.tz or "UTC", time_format="HH:mm")

    def user_message(self, env=None):
        """The translated message of R17 for this error, in ``env``'s language."""
        if env is None:
            env = self.log.env if self.log else None
        if env is None:
            raise ValueError("user_message() needs an environment")
        params = self.params
        provider = params.get("provider") or ""
        company = params.get("company") or ""
        kind = self.kind
        if kind == "timeout":
            return env._(
                "The model did not answer within %(seconds)s seconds. "
                "Please try again later.",
                seconds=params.get("seconds") or "",
            )
        if kind == "unreachable":
            return env._(
                "Could not connect to the model's service (%(provider)s).",
                provider=provider,
            )
        if kind == "auth":
            return env._(
                "The service refused the access key. Please tell an administrator."
            )
        if kind == "busy":
            return env._(
                "The model's service is busy or is limiting requests. "
                "Please try again in a few minutes."
            )
        if kind == "server":
            return env._(
                "The model's service returned an error (%(status)s).",
                status=self.http_status or "",
            )
        if kind == "config":
            return env._(
                "The provider's settings are not valid: %(detail)s.",
                detail=self._detail_text(env),
            )
        if kind == "bad_response":
            return env._("The model's answer could not be read.")
        if kind == "truncated":
            return env._(
                "The model's answer was cut short. Ask an administrator to raise "
                "the maximum number of answer tokens."
            )
        if kind == "tool_call":
            return env._("The model's answer asked to run an action and was discarded.")
        if kind == "refused":
            return env._("The model declined to answer this request.")
        if kind == "filtered":
            return env._("The service blocked the answer with its content filter.")
        if kind == "paused":
            return env._(
                "Provider %(provider)s failed several times in a row. "
                "It will be tried again from %(time)s.",
                provider=provider,
                time=self._time_text(env),
            )
        if kind == "budget":
            return env._(
                "The monthly limit of %(what)s of %(company)s was reached.",
                what=self._what_text(env),
                company=company,
            )
        return env._("This provider cannot be used for %(company)s.", company=company)


def error_from_http_status(status, error_code=None):
    """R17, R73, R94: the error for an HTTP status that is not a success.

    Provider modules call it for every answer whose status is not 2xx; the
    provider's own error text is never passed in.
    """
    if 300 <= status < 400:
        kind, detail = "config", "redirect"
    elif status in (401, 403):
        kind, detail = "auth", None
    elif status in (429, 503):
        kind, detail = "busy", None
    elif status == 404:
        kind, detail = "config", "model_not_found"
    elif status == 413:
        kind, detail = "config", "too_large"
    elif 400 <= status < 500:
        kind, detail = "config", "bad_request"
    elif status >= 500:
        kind, detail = "server", None
    else:
        kind, detail = "bad_response", None
    return LanguageModelError(
        kind, detail=detail, http_status=status, error_code=error_code
    )
