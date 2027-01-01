# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Provider kind ``ollama``: a model on the business's own server, through
Ollama's HTTP API (spec crm_lead_suggestion section E.1, R70 to R74)."""

import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.language_model_provider.tools.request import LanguageModelError

# R74: what of the server's version we show, in our notification.
VERSION_STRIP_RE = re.compile(r"[^0-9A-Za-z._+-]")


def _count(value):
    """A token count of the answer, or None (R72, R15)."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


class LanguageModelProvider(models.Model):
    _inherit = "language.model.provider"

    kind = fields.Selection(
        selection_add=[("ollama", "Ollama (own server)")],
        ondelete={"ollama": "cascade"},
    )
    # R70
    ollama_num_ctx = fields.Integer(
        string="Context size (tokens)",
        default=8192,
        help="0 means it is not sent, and the server uses its own default.",
    )
    ollama_keep_alive = fields.Char(
        string="Keep the model loaded (for example 5m)",
        help="Empty means it is not sent.",
    )

    @api.model
    def _kind_defaults(self, kind):
        """R70: the defaults of the kind ``ollama``."""
        if kind == "ollama":
            return {
                "base_url": "http://localhost:11434",
                "location": "on_premises",
                "timeout": 120,
                "price_input": 0.0,
                "price_output": 0.0,
            }
        return super()._kind_defaults(kind)

    def _kind_sends_key(self):
        """R70, R71: this kind never sends a key."""
        self.ensure_one()
        return self.kind != "ollama" and super()._kind_sends_key()

    @api.constrains("ollama_num_ctx")
    def _check_ollama_num_ctx(self):
        for provider in self:
            if provider.ollama_num_ctx < 0:
                raise ValidationError(
                    self.env._("The context size cannot be negative.")
                )

    # -- sending (R71, R72, R73) -----------------------------------------------

    def _ollama_payload(self, request):
        """R71, R13: the body of ``POST /api/chat``. Two messages, and none of
        ``tools``, ``think``, ``images``, ``template``, ``raw`` or ``context``."""
        self.ensure_one()
        provider = self.sudo()
        body = {
            "model": provider.model_name,
            "messages": [
                {"role": "system", "content": request.system_text},
                {"role": "user", "content": request.user_text},
            ],
            "stream": False,
        }
        if request.json_schema:
            body["format"] = request.json_schema
        options = {}
        if provider.send_temperature:
            options["temperature"] = provider.temperature
        options["num_predict"] = provider.max_output_tokens
        if provider.ollama_num_ctx > 0:
            options["num_ctx"] = provider.ollama_num_ctx
        if options:
            body["options"] = options
        keep_alive = (provider.ollama_keep_alive or "").strip()
        if keep_alive:
            body["keep_alive"] = keep_alive
        return body

    @api.model
    def _ollama_answer(self, body):
        """R72: the answer of ``/api/chat`` as the dict of R12 step 4.

        ``message.thinking`` is never read. The text of the answer is the only
        text taken from it.
        """
        message = body.get("message")
        if not isinstance(message, dict):
            raise LanguageModelError("bad_response")
        tool_calls = message.get("tool_calls")
        tool_call = isinstance(tool_calls, list) and bool(tool_calls)
        content = message.get("content")
        if not tool_call and (
            not isinstance(content, str) or body.get("done") is not True
        ):
            raise LanguageModelError("bad_response")
        return {
            "text": content if isinstance(content, str) and not tool_call else "",
            "input_tokens": _count(body.get("prompt_eval_count")),
            "output_tokens": _count(body.get("eval_count")),
            "finish_reason": "length"
            if body.get("done_reason") == "length"
            else "stop",
            "tool_call": tool_call,
        }

    def _send_ollama(self, request):
        """R71 to R73: one ``POST {base_url}/api/chat``. The key, if any, is
        never sent (R70)."""
        self.ensure_one()
        provider = self.sudo()
        response = provider._http_send(
            "POST",
            "/api/chat",
            provider._ollama_payload(request),
            {"Content-Type": "application/json"},
        )
        return self._ollama_answer(provider._http_json(response))

    # -- connection test (R74) -------------------------------------------------

    def _ollama_has_model(self, models_list):
        """R74: whether an entry of ``/api/tags`` is the provider's model."""
        self.ensure_one()
        model_name = self.sudo().model_name or ""
        names = {model_name}
        if ":" not in model_name:
            names.add(f"{model_name}:latest")
        return any(
            isinstance(entry, dict)
            and (entry.get("name") in names or entry.get("model") in names)
            for entry in models_list
        )

    def _test_connection_ollama(self):
        """R74: ``GET /api/version``, then ``GET /api/tags``. Sends no business
        data."""
        self.ensure_one()
        provider = self.sudo()
        version_body = provider._http_json(provider._http_send("GET", "/api/version"))
        version = version_body.get("version")
        version = (
            VERSION_STRIP_RE.sub("", version)[:32] if isinstance(version, str) else ""
        )
        if not version:
            raise LanguageModelError("bad_response")
        tags = provider._http_json(provider._http_send("GET", "/api/tags"))
        models_list = tags.get("models")
        if not isinstance(models_list, list):
            raise LanguageModelError("bad_response")
        if provider._ollama_has_model(models_list):
            return {
                "type": "success",
                "message": self.env._(
                    "Connection works. Ollama %(version)s; the model %(model)s is "
                    "available.",
                    version=version,
                    model=provider.model_name,
                ),
            }
        return {
            "type": "warning",
            "message": self.env._(
                "Connection works, but the model %(model)s is not installed on the "
                "server.",
                model=provider.model_name,
            ),
        }
