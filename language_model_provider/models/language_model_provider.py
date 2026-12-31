# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Providers of language models and the interface features call
(spec crm_lead_suggestion section A)."""

import hashlib
import ipaddress
import json
import logging
import time
from datetime import timedelta
from urllib.parse import urlsplit

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.modules import module as odoo_module
from odoo.tools import float_compare

from ..tools import fake as fake_tools
from ..tools.request import (
    FAILURE_KINDS,
    LanguageModelError,
    LanguageModelRequest,
    LanguageModelResult,
    error_from_http_status,
    estimate_tokens,
)

_logger = logging.getLogger(__name__)

# R14: answers are cut to this many characters.
MAX_ANSWER_CHARS = 20000
# R11: hosts to which a key may go over plain http.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
# R10: (field, minimum, maximum).
RANGES = (
    ("timeout", 5, 300),
    ("max_output_tokens", 50, 8000),
    ("temperature", 0, 2),
    ("failure_threshold", 1, 20),
    ("pause_minutes", 1, 120),
)

LOCATIONS = [
    ("on_premises", "On our own servers"),
    ("in_country", "Service in the company's country"),
    ("abroad", "Service in another country"),
]


def running_tests():
    """R4: True while automated tests run."""
    return bool(odoo_module.current_test)


class LanguageModelProvider(models.Model):
    _name = "language.model.provider"
    _description = "Language model provider"
    _order = "name, id"

    name = fields.Char(required=True)
    # R10: provider modules add their kinds with selection_add.
    kind = fields.Selection(
        [("fake", "Test (offline)")],
        required=True,
    )
    active = fields.Boolean(default=True)
    company_ids = fields.Many2many(
        "res.company",
        "language_model_provider_res_company_rel",
        "provider_id",
        "company_id",
        string="Companies",
        help="Leave empty to allow every company.",
    )
    base_url = fields.Char(
        string="Service address",
        required=True,
        groups="base.group_system",
    )
    model_name = fields.Char(string="Model", required=True)
    api_key = fields.Char(
        string="Access key",
        groups="base.group_system",
        copy=False,
        prefetch=False,
    )
    # The form never shows a saved key back (R10): it shows this empty field, and
    # whatever is typed in it replaces the key.
    api_key_input = fields.Char(
        string="New access key",
        compute="_compute_api_key_input",
        inverse="_inverse_api_key_input",
        groups="base.group_system",
    )
    api_key_set = fields.Boolean(
        string="Key saved",
        compute="_compute_api_key_input",
        groups="base.group_system",
    )
    location = fields.Selection(
        LOCATIONS,
        string="Service location",
        required=True,
    )
    timeout = fields.Integer(
        string="Maximum waiting time (s)",
        default=60,
    )
    max_output_tokens = fields.Integer(
        string="Maximum answer tokens",
        default=1000,
    )
    send_temperature = fields.Boolean(default=True)
    temperature = fields.Float(default=0.2)
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    price_input = fields.Float(
        string="Price per million input tokens",
        digits=(16, 6),
    )
    price_output = fields.Float(
        string="Price per million output tokens",
        digits=(16, 6),
    )
    failure_threshold = fields.Integer(
        string="Failures in a row before pausing",
        default=3,
    )
    pause_minutes = fields.Integer(
        string="Pause minutes",
        default=5,
    )
    failure_count = fields.Integer(readonly=True, copy=False)
    paused_until = fields.Datetime(readonly=True, copy=False)
    pause_notice = fields.Char(compute="_compute_pause_notice")

    # -- fields ----------------------------------------------------------------

    @api.depends("api_key")
    def _compute_api_key_input(self):
        for provider in self:
            provider.api_key_input = False
            provider.api_key_set = bool(provider.api_key)

    def _inverse_api_key_input(self):
        for provider in self:
            if provider.api_key_input:
                provider.api_key = provider.api_key_input

    @api.depends("paused_until")
    def _compute_pause_notice(self):
        now = fields.Datetime.now()
        for provider in self:
            until = provider.paused_until
            if until and now < until:
                provider.pause_notice = self.env._(
                    "Paused until %(time)s",
                    time=LanguageModelError("paused", until=until)._time_text(self.env),
                )
            else:
                provider.pause_notice = False

    # -- kinds -------------------------------------------------------------------

    @api.model
    def _kind_defaults(self, kind):
        """Values a kind sets when it is chosen (R10, R70, R90).

        Extension point: provider modules return their own defaults for their kind
        and call ``super()`` for the others.
        """
        if kind == "fake":
            return {
                "base_url": "http://localhost",
                "location": "on_premises",
                "timeout": 60,
            }
        return {}

    @api.onchange("kind")
    def _onchange_kind(self):
        for provider in self:
            if provider.kind:
                provider.update(self._kind_defaults(provider.kind))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            for key, value in self._kind_defaults(vals.get("kind")).items():
                vals.setdefault(key, value)
        return super().create(vals_list)

    def _kind_sends_key(self):
        """R11: False for a kind that never sends the saved key (extension
        point). Its address may then be http:// on another machine."""
        self.ensure_one()
        return True

    def _kind_available(self):
        """R4: the kind has a sending method, and ``fake`` only while tests run."""
        self.ensure_one()
        if self.kind == "fake" and not running_tests():
            return False
        return hasattr(self, f"_send_{self.kind}")

    # -- constraints -------------------------------------------------------------

    @api.constrains("kind")
    def _check_kind_fake(self):
        """R4: the fake kind exists only while tests run."""
        if not running_tests() and any(p.kind == "fake" for p in self):
            raise ValidationError(
                self.env._("This kind of provider exists only for automated tests.")
            )

    def _address_problem(self):
        """R11: None, or the message of the first address rule broken."""
        self.ensure_one()
        provider = self.sudo()
        url = (provider.base_url or "").strip()
        lowered = url.lower()
        if not (lowered.startswith("http://") or lowered.startswith("https://")):
            return self.env._(
                "The service address must start with http:// or https://."
            )
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
        except ValueError:
            parts, host = None, ""
        if parts is None or not host or "@" in parts.netloc or "?" in url or "#" in url:
            return self.env._(
                "The service address cannot contain a user, a password, "
                "parameters or a fragment."
            )
        if (
            provider.api_key
            and provider._kind_sends_key()
            and parts.scheme.lower() != "https"
        ):
            if host.lower() not in LOCAL_HOSTS and not self._is_loopback(host):
                return self.env._(
                    "An access key is only sent over https:// "
                    "(or to this same machine)."
                )
        return None

    @staticmethod
    def _is_loopback(host):
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return str(address) in LOCAL_HOSTS

    @api.constrains("base_url", "api_key", "kind")
    def _check_address(self):
        for provider in self:
            problem = provider._address_problem()
            if problem:
                raise ValidationError(problem)

    @api.constrains(*(name for name, _low, _high in RANGES))
    def _check_ranges(self):
        for provider in self:
            for name, low, high in RANGES:
                if not low <= provider[name] <= high:
                    raise ValidationError(
                        self.env._(
                            "%(field)s must be between %(low)s and %(high)s.",
                            field=self._fields[name]._description_string(self.env),
                            low=low,
                            high=high,
                        )
                    )

    @api.constrains("price_input", "price_output")
    def _check_prices(self):
        for provider in self:
            if provider.price_input < 0 or provider.price_output < 0:
                raise ValidationError(self.env._("Prices cannot be negative."))

    # -- the interface (R12) ---------------------------------------------------

    def _check_usable(self, company):
        """R12 step 1: may ``company`` use this provider now?

        Raises ``LanguageModelError("not_allowed")`` (or ``config`` when the kind
        is not available, R4).
        """
        self.ensure_one()
        provider = self.sudo()
        not_allowed = LanguageModelError(
            "not_allowed", company=company.name, provider=provider.name
        )
        if not provider.active:
            raise not_allowed
        if provider.company_ids and company not in provider.company_ids:
            raise not_allowed
        if provider._address_problem():
            raise not_allowed
        if not provider._kind_available():
            raise LanguageModelError(
                "config", detail="kind_unavailable", provider=provider.name
            )
        company = company.sudo()
        if not company.language_model_enabled:
            raise not_allowed
        if provider.location == "abroad" and company.language_model_transfer_basis in (
            False,
            "none",
        ):
            raise not_allowed
        return True

    def _check_pause(self):
        """R12 step 2, R18."""
        self.ensure_one()
        provider = self.sudo()
        if provider.paused_until and fields.Datetime.now() < provider.paused_until:
            raise LanguageModelError(
                "paused", provider=provider.name, until=provider.paused_until
            )

    @api.model
    def _month_bounds(self):
        """R52: the current calendar month in UTC."""
        now = fields.Datetime.now()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = (start + timedelta(days=32)).replace(day=1)
        return start, end

    def _month_rows_domain(self, company):
        start, end = self._month_bounds()
        return [
            ("company_id", "=", company.id),
            ("sent", "=", True),
            ("purpose", "!=", "connection_test"),
            ("date", ">=", start),
            ("date", "<", end),
        ]

    def _cost(self, input_tokens, output_tokens, company):
        """R53: (cost in the provider's currency, the same in ``company``'s)."""
        self.ensure_one()
        provider = self.sudo()
        cost = (
            (input_tokens or 0) * provider.price_input
            + (output_tokens or 0) * provider.price_output
        ) / 1000000
        if not cost:
            return 0.0, 0.0
        cost_company = provider.currency_id._convert(
            cost,
            company.currency_id,
            company,
            fields.Date.context_today(self),
            round=False,
        )
        return cost, cost_company

    def _check_limits(self, company, request):
        """R12 step 3, R52: the monthly limits of ``company``."""
        self.ensure_one()
        company = company.sudo()
        Log = self.env["language.model.request"].sudo()
        domain = self._month_rows_domain(company)
        params = {"company": company.name, "provider": self.sudo().name}
        limit = company.language_model_monthly_requests
        if limit and Log.search_count(domain) >= limit:
            raise LanguageModelError("budget", detail="requests", **params)
        limit = company.language_model_user_monthly_requests
        user = self.env.user
        if limit and Log.search_count(domain + [("user_id", "=", user.id)]) >= limit:
            raise LanguageModelError(
                "budget", detail="user_requests", user=user.name, **params
            )
        limit = company.language_model_monthly_cost
        if limit:
            [(spent,)] = Log._read_group(domain, [], ["cost_company:sum"])
            _cost, estimate = self._cost(
                request.estimated_input_tokens,
                self.sudo().max_output_tokens,
                company,
            )
            if float_compare((spent or 0.0) + estimate, limit, precision_digits=6) > 0:
                raise LanguageModelError("budget", detail="cost", **params)

    def _check_answer(self, answer):
        """R14: the answer's text, or an error."""
        if not isinstance(answer, dict):
            raise LanguageModelError("bad_response")
        if answer.get("tool_call"):
            raise LanguageModelError("tool_call")
        text = answer.get("text")
        if not isinstance(text, str):
            raise LanguageModelError("bad_response")
        text = text[:MAX_ANSWER_CHARS]
        if not text.strip():
            raise LanguageModelError("bad_response")
        return text

    def _fill_error_params(self, error, company):
        provider = self.sudo()
        error.params.setdefault("provider", provider.name)
        error.params.setdefault("company", company.name)
        error.params.setdefault("seconds", provider.timeout)

    def _count_failure(self, kind):
        """R18: count a failure of the service, and pause at the threshold."""
        provider = self.sudo()
        if kind not in FAILURE_KINDS:
            return
        count = provider.failure_count + 1
        if count >= provider.failure_threshold:
            provider.write(
                {
                    "failure_count": 0,
                    "paused_until": fields.Datetime.now()
                    + timedelta(minutes=provider.pause_minutes),
                }
            )
        else:
            provider.write({"failure_count": count})

    def _count_success(self):
        provider = self.sudo()
        if provider.failure_count:
            provider.write({"failure_count": 0})

    def _generate(self, request, company=None):
        """R12: send ``request`` and return a :class:`LanguageModelResult`.

        ``company`` defaults to the user's current company (R5). Raises
        :class:`LanguageModelError`; every outcome writes one log row (R50),
        available as ``result.log`` or ``error.log``. Callers catch the error and
        show ``error.user_message(env)`` instead of letting it roll back the
        transaction.
        """
        self.ensure_one()
        if not isinstance(request, LanguageModelRequest):
            raise TypeError("_generate() needs a LanguageModelRequest")
        company = company or self.env.company
        provider = self.sudo()
        # Steps 1 to 3: nothing is sent when one fails.
        try:
            self._check_usable(company)
            self._check_pause()
            self._check_limits(company, request)
        except LanguageModelError as error:
            self._fill_error_params(error, company)
            error.log = self._log_call(request, company, "refused", error=error)
            raise
        # Step 4: send.
        started = time.monotonic()
        answer = None
        try:
            answer = getattr(provider, f"_send_{provider.kind}")(request)
            text = self._check_answer(answer)
        except LanguageModelError as error:
            duration_ms = int((time.monotonic() - started) * 1000)
            self._fill_error_params(error, company)
            self._count_failure(error.kind)
            tokens = self._tokens(request, answer, "") if answer else {}
            error.log = self._log_call(
                request,
                company,
                "error",
                error=error,
                sent=True,
                duration_ms=duration_ms,
                **tokens,
            )
            raise
        duration_ms = int((time.monotonic() - started) * 1000)
        # Steps 5 and 6.
        tokens = self._tokens(request, answer, text)
        self._count_success()
        log = self._log_call(
            request,
            company,
            "ok",
            sent=True,
            duration_ms=duration_ms,
            **tokens,
        )
        finish_reason = "length" if answer.get("finish_reason") == "length" else "stop"
        return LanguageModelResult(
            text=text,
            input_tokens=tokens["input_tokens"],
            output_tokens=tokens["output_tokens"],
            tokens_estimated=tokens["tokens_estimated"],
            finish_reason=finish_reason,
            log=log.with_env(self.env),
        )

    @staticmethod
    def _tokens(request, answer, text):
        """R15: the provider's counts, or estimates."""
        input_tokens = answer.get("input_tokens")
        output_tokens = answer.get("output_tokens")
        estimated = False
        if not isinstance(input_tokens, int) or isinstance(input_tokens, bool):
            input_tokens = request.estimated_input_tokens
            estimated = True
        if not isinstance(output_tokens, int) or isinstance(output_tokens, bool):
            output_tokens = estimate_tokens(text)
            estimated = True
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "tokens_estimated": estimated,
        }

    @staticmethod
    def _request_hash(request):
        if request.request_hash:
            return request.request_hash
        content = f"{request.system_text}\n{request.user_text}"
        return hashlib.sha256(content.encode()).hexdigest()

    def _log_call(
        self,
        request,
        company,
        status,
        error=None,
        reason=None,
        sent=False,
        duration_ms=0,
        input_tokens=0,
        output_tokens=0,
        tokens_estimated=False,
    ):
        """R50: write one log row, without any of the texts."""
        self.ensure_one()
        provider = self.sudo()
        cost, cost_company = (0.0, 0.0)
        if sent and (input_tokens or output_tokens):
            cost, cost_company = self._cost(input_tokens, output_tokens, company)
        values = {
            "date": fields.Datetime.now(),
            "user_id": self.env.user.id,
            "company_id": company.id,
            "purpose": request.purpose,
            "res_model": request.res_model or False,
            "res_id": request.res_id or False,
            "provider_id": provider.id,
            "provider_kind": provider.kind,
            "model_name": provider.model_name,
            "location": provider.location,
            "status": status,
            "error_kind": error.kind if error else False,
            "reason": reason or False,
            "http_status": (error.http_status or 0) if error else 0,
            "error_code": (error.error_code or False) if error else False,
            "sent": sent,
            "fields_sent": ",".join(request.fields_sent) if sent else False,
            "message_count": request.message_count if sent else 0,
            "chars_sent": request.chars if sent else 0,
            "masked": request.masked,
            "request_hash": self._request_hash(request),
            "duration_ms": duration_ms,
            "input_tokens": input_tokens if sent else 0,
            "output_tokens": output_tokens if sent else 0,
            "tokens_estimated": tokens_estimated if sent else False,
            "cost": cost,
            "cost_currency_id": provider.currency_id.id,
            "cost_company": cost_company,
        }
        return self.env["language.model.request"].sudo().create(values)

    def _log_without_call(
        self, request, status, error_kind=None, reason=None, company=None
    ):
        """R51: a log row for something a feature did without calling: an answer
        reused (``cache``) or a refusal before sending (``excluded``,
        ``refused``)."""
        self.ensure_one()
        if status not in ("cache", "excluded", "refused"):
            raise ValueError(f"Not a status for a row without a call: {status}")
        company = company or self.env.company
        error = LanguageModelError(error_kind) if error_kind else None
        log = self._log_call(request, company, status, error=error, reason=reason)
        return log.with_env(self.env)

    # -- sending, per kind -----------------------------------------------------

    def _send_fake(self, request):
        """R4: the fake model answers from its queue, only while tests run."""
        fake = fake_tools.active_fake()
        if not running_tests():
            raise LanguageModelError("config", detail="kind_unavailable")
        if fake is None:
            raise AssertionError(
                "A provider of kind 'fake' was called outside fake_language_model()."
            )
        return fake.receive(request)

    def _test_connection_fake(self):
        fake = fake_tools.active_fake()
        if not running_tests():
            raise LanguageModelError("config", detail="kind_unavailable")
        if fake is None:
            raise AssertionError(
                "A provider of kind 'fake' was tested outside fake_language_model()."
            )
        fake.test_connection()
        return {
            "type": "success",
            "message": self.env._("The connection works (test model, no network)."),
        }

    # -- HTTP helpers for provider modules -------------------------------------

    def _http_url(self, path):
        """``base_url`` without its trailing ``/``, then ``path`` (R71, R91)."""
        self.ensure_one()
        base = (self.sudo().base_url or "").strip().rstrip("/")
        return f"{base}/{path.lstrip('/')}"

    def _http_send(self, method, path, payload=None, headers=None):
        """Send one HTTP request to this provider and return the response.

        For provider modules (R11, R17, R73): checks the address rules again,
        never follows redirects, waits at most ``timeout`` seconds, and turns
        transport failures and non-2xx statuses into :class:`LanguageModelError`,
        with the error code that :meth:`_http_error_code` reads. The provider's
        own error text is never kept.
        """
        self.ensure_one()
        provider = self.sudo()
        if provider._address_problem():
            raise LanguageModelError("config", detail="bad_request")
        try:
            response = requests.request(
                method,
                provider._http_url(path),
                json=payload,
                headers=headers or {},
                timeout=provider.timeout,
                allow_redirects=False,
            )
        except requests.exceptions.Timeout as exc:
            raise LanguageModelError("timeout", seconds=provider.timeout) from exc
        except requests.exceptions.ConnectionError as exc:
            raise LanguageModelError("unreachable", provider=provider.name) from exc
        except requests.exceptions.RequestException as exc:
            raise LanguageModelError("config", detail="bad_request") from exc
        if not 200 <= response.status_code < 300:
            raise error_from_http_status(
                response.status_code, provider._http_error_code(response)
            )
        return response

    def _http_error_code(self, response):
        """The provider's error code in an error answer, or None.

        Extension point: each kind reads its own error format (R94). The base
        keeps none (R73).
        """
        return

    @staticmethod
    def _http_json(response):
        """The answer's body as a JSON object, or ``bad_response``."""
        try:
            body = response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise LanguageModelError("bad_response") from exc
        if not isinstance(body, dict):
            raise LanguageModelError("bad_response")
        return body

    # -- buttons ---------------------------------------------------------------

    def _notification(self, notification_type, message, sticky=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": notification_type,
                "message": message,
                "sticky": sticky,
            },
        }

    def action_test_connection(self):
        """R16: "Test connection". Sends no business data, ignores the company
        switch, the legal choices, the limits and the pause; writes one log row
        with purpose ``connection_test``."""
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(
                self.env._("Only administrators can test a provider's connection.")
            )
        company = self.env.company
        request = LanguageModelRequest(
            purpose="connection_test",
            res_model=self._name,
            res_id=self.id,
            system_text="",
            user_text="",
        )
        started = time.monotonic()
        try:
            if not self._kind_available():
                raise LanguageModelError("config", detail="kind_unavailable")
            outcome = getattr(self.sudo(), f"_test_connection_{self.kind}")()
        except LanguageModelError as error:
            self._fill_error_params(error, company)
            error.log = self._log_call(
                request,
                company,
                "error",
                error=error,
                sent=True,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return self._notification("danger", error.user_message(self.env))
        self._log_call(
            request,
            company,
            "ok",
            sent=True,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return self._notification(outcome["type"], outcome["message"])

    def action_clear_pause(self):
        """R18: "Remove the pause" (administrators)."""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators can remove a pause."))
        self.write({"paused_until": False})
        return True

    def action_clear_api_key(self):
        """Remove the saved key."""
        self.write({"api_key": False})
        return True
