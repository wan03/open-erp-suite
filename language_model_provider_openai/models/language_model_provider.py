# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Provider kind ``openai``: a paid hosted service, through the OpenAI-compatible
Chat Completions API, with the business's own key (spec crm_lead_suggestion
section E.2, R90 to R96)."""

from odoo import api, fields, models

from odoo.addons.language_model_provider.tools.request import LanguageModelError


def _count(value):
    """A token count of the answer, or None (R92, R15)."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


class LanguageModelProvider(models.Model):
    _inherit = "language.model.provider"

    kind = fields.Selection(
        selection_add=[("openai", "Service compatible with the OpenAI API (with key)")],
        ondelete={"openai": "cascade"},
    )
    # R90
    openai_token_field = fields.Selection(
        [
            ("max_completion_tokens", "max_completion_tokens"),
            ("max_tokens", "max_tokens"),
        ],
        string="Field for the maximum of tokens",
        default="max_completion_tokens",
        help="Older compatible servers only know max_tokens.",
    )
    openai_response_format = fields.Selection(
        [
            ("json_schema", "JSON schema"),
            ("json_object", "JSON object"),
            ("none", "None"),
        ],
        string="Requested answer format",
        default="json_schema",
        help="How a feature's structured answer is asked for. Choose a simpler "
        "format if the service rejects the requests.",
    )
    openai_store_false = fields.Boolean(
        string="Ask the service not to store the requests (store: false)",
        default=True,
    )

    @api.model
    def _kind_defaults(self, kind):
        """R90: the defaults of the kind ``openai``."""
        if kind == "openai":
            return {
                "base_url": "https://api.openai.com/v1",
                "location": "abroad",
                "timeout": 60,
            }
        return super()._kind_defaults(kind)

    # -- sending (R91 to R95) --------------------------------------------------

    def _openai_headers(self):
        """R91, R95: the key goes only in the ``Authorization`` header, and only
        when there is one."""
        self.ensure_one()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        key = (self.sudo().api_key or "").strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _openai_payload(self, request):
        """R91, R13: the body of ``POST /chat/completions``. Two messages, and
        none of the keys the spec lists as never sent."""
        self.ensure_one()
        provider = self.sudo()
        body = {
            "model": provider.model_name,
            "messages": [
                {"role": "system", "content": request.system_text},
                {"role": "user", "content": request.user_text},
            ],
        }
        token_field = provider.openai_token_field or "max_completion_tokens"
        body[token_field] = provider.max_output_tokens
        if provider.send_temperature:
            body["temperature"] = provider.temperature
        if request.json_schema:
            if provider.openai_response_format == "json_schema":
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": request.schema_name,
                        "schema": request.json_schema,
                        "strict": True,
                    },
                }
            elif provider.openai_response_format == "json_object":
                body["response_format"] = {"type": "json_object"}
        if provider.openai_store_false:
            body["store"] = False
        return body

    @api.model
    def _openai_answer(self, body):
        """R92, R93: the answer as the dict of R12 step 4, or the error of its
        special case, checked in the spec's order."""
        choices = body.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(message, dict):
            raise LanguageModelError("bad_response")
        finish_reason = choice.get("finish_reason")
        tool_calls = message.get("tool_calls")
        tool_call = (
            (isinstance(tool_calls, list) and bool(tool_calls))
            or bool(message.get("function_call"))
            or finish_reason in ("tool_calls", "function_call")
        )
        usage = body.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        content = message.get("content")
        answer = {
            "text": "",
            "input_tokens": _count(usage.get("prompt_tokens")),
            "output_tokens": _count(usage.get("completion_tokens")),
            "finish_reason": "length" if finish_reason == "length" else "stop",
            "tool_call": tool_call,
        }
        if tool_call:
            return answer
        refusal = message.get("refusal")
        if isinstance(refusal, str) and refusal.strip():
            raise LanguageModelError("refused")
        if finish_reason == "content_filter":
            raise LanguageModelError("filtered")
        if not isinstance(content, str):
            raise LanguageModelError("bad_response")
        answer["text"] = content
        return answer

    def _http_error_code(self, response):
        """R94: ``error.code`` if it is a string, else ``error.type``. The
        service's message is never read. A code that repeats the key is not
        kept (R95)."""
        if self.kind != "openai":
            return super()._http_error_code(response)
        try:
            body = response.json()
        except ValueError:
            return None
        error = body.get("error") if isinstance(body, dict) else None
        if not isinstance(error, dict):
            return None
        code = error.get("code")
        if not (isinstance(code, str) and code):
            code = error.get("type")
        if not isinstance(code, str):
            return None
        key = (self.sudo().api_key or "").strip()
        if key and key in code:
            return None
        return code

    def _send_openai(self, request):
        """R91 to R95: one ``POST {base_url}/chat/completions``."""
        self.ensure_one()
        provider = self.sudo()
        response = provider._http_send(
            "POST",
            "/chat/completions",
            provider._openai_payload(request),
            provider._openai_headers(),
        )
        return self._openai_answer(provider._http_json(response))

    # -- connection test (R96) -------------------------------------------------

    def _test_connection_openai(self):
        """R96: ``GET {base_url}/models`` with the same headers. Sends no
        business data."""
        self.ensure_one()
        provider = self.sudo()
        model = provider.model_name
        try:
            response = provider._http_send(
                "GET", "/models", headers=provider._openai_headers()
            )
        except LanguageModelError as error:
            if error.http_status == 404:
                return {
                    "type": "warning",
                    "message": self.env._(
                        "Connection works, but the service does not publish its "
                        "list of models. Check the model's name."
                    ),
                }
            raise
        data = provider._http_json(response).get("data")
        if not isinstance(data, list):
            raise LanguageModelError("bad_response")
        if any(isinstance(entry, dict) and entry.get("id") == model for entry in data):
            return {
                "type": "success",
                "message": self.env._(
                    "Connection works; the model %(model)s is available.",
                    model=model,
                ),
            }
        return {
            "type": "warning",
            "message": self.env._(
                "Connection works, but the service does not offer the model %(model)s.",
                model=model,
            ),
        }
