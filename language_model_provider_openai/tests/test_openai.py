# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 30 to 37 of spec crm_lead_suggestion (step 2b), with the fake
HTTP server of R3: no network."""

import json
import logging

import requests

from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from odoo.addons.language_model_provider.tests.common import (
    catch_language_model_error,
    make_request,
)

from .common import (
    CHAT_URL,
    KEY,
    MODELS_URL,
    SCHEMA_R132,
    OpenAICommon,
    openai_answer,
)
from .fake_server import fake_http_server

# R91: keys a request never has.
NEVER_SENT = (
    "tools",
    "tool_choice",
    "parallel_tool_calls",
    "functions",
    "function_call",
    "user",
    "safety_identifier",
    "prompt_cache_key",
    "metadata",
    "n",
    "stream",
    "logprobs",
    "audio",
    "modalities",
    "web_search_options",
    "prediction",
)

MESSAGES = [
    {"role": "system", "content": "S"},
    {"role": "user", "content": "U"},
]


@tagged("post_install", "-at_install")
class TestOpenAI(OpenAICommon):
    def _request(self, **values):
        vals = {"system_text": "S", "user_text": "U"}
        vals.update(values)
        return make_request(**vals)

    def _schema_request(self):
        return self._request(json_schema=SCHEMA_R132, schema_name="lead_suggestion")

    def _generate(self, request=None):
        return self.ph.with_user(self.u1)._generate(request or self._request())

    def _error(self, request=None):
        return catch_language_model_error(
            self, self.ph.with_user(self.u1)._generate, request or self._request()
        )

    def _log_text(self, log):
        """Every stored value of a log row, as one text."""
        return json.dumps(log.sudo().read()[0], default=str)

    def _test_connection(self):
        action = (
            self.ph.with_user(self.admin)
            .with_context(lang="es_ES")
            .action_test_connection()
        )
        self.assertEqual(action["tag"], "display_notification")
        return action["params"]

    def _assert_never_sent(self, server):
        for call in server.calls:
            body = call["json"] or {}
            for key in NEVER_SENT:
                self.assertNotIn(key, body)
            for message in body.get("messages", []):
                self.assertEqual(set(message), {"role", "content"})

    def _assert_key_only_in_header(self, server):
        """R95: the key travels only in the ``Authorization`` header."""
        for call in server.calls:
            self.assertNotIn("sk-prueba", call["url"])
            others = dict(call)
            others["headers"] = {
                name: value
                for name, value in call["headers"].items()
                if name != "Authorization"
            }
            self.assertNotIn("sk-prueba", json.dumps(others, default=str))
            self.assertTrue(call["url"].startswith("https://api.ejemplo.test/"))

    # -- test 30 ---------------------------------------------------------------

    def test_30_kind_defaults(self):
        """Test 30 (R90): choosing the kind sets its defaults; the key field and
        the kind's own fields are on the form. Nothing is sent (R1)."""
        with fake_http_server() as server:
            form = Form(self.env["language.model.provider"].with_user(self.admin))
            form.name = "Servicio"
            form.kind = "openai"
            self.assertEqual(form.base_url, "https://api.openai.com/v1")
            self.assertEqual(form.location, "abroad")
            self.assertEqual(form.timeout, 60)
            self.assertEqual(form.openai_token_field, "max_completion_tokens")
            self.assertEqual(form.openai_response_format, "json_schema")
            self.assertTrue(form.openai_store_false)
            for name in (
                "api_key_input",
                "openai_token_field",
                "openai_response_format",
                "openai_store_false",
            ):
                self.assertFalse(form._get_modifier(name, "invisible"), name)
            form.model_name = "modelo-prueba"
            form.api_key_input = "sk-nueva-456"
            provider = form.save()
        self.assertEqual(server.calls, [])
        self.assertEqual(provider.sudo().api_key, "sk-nueva-456")
        # R10: the saved key is never shown back.
        self.assertFalse(provider.sudo().api_key_input)
        self.assertEqual(
            (self.ph.location, self.ph.timeout),
            ("abroad", 60),
        )

    def test_30_extra_fields_only_for_kind(self):
        """R90: the kind's fields are on the form only for this kind."""
        form = Form(self.env["language.model.provider"].with_user(self.admin))
        form.kind = "fake"
        for name in (
            "openai_token_field",
            "openai_response_format",
            "openai_store_false",
        ):
            self.assertTrue(form._get_modifier(name, "invisible"), name)

    def test_30_installation_sends_nothing(self):
        """R1: the module has no scheduled action."""
        crons = self.env["ir.model.data"].search(
            [
                ("module", "=", "language_model_provider_openai"),
                ("model", "=", "ir.cron"),
            ]
        )
        self.assertFalse(crons)

    # -- test 31 ---------------------------------------------------------------

    def test_31_request(self):
        """Test 31 (R91, R13): one POST with exactly the headers and body of the
        spec."""
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._schema_request())
        self.assertEqual(len(server.calls), 1)
        call = server.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], CHAT_URL)
        self.assertEqual(
            call["headers"],
            {
                "Authorization": f"Bearer {KEY}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        self.assertEqual(call["timeout"], 60)
        self.assertIs(call["allow_redirects"], False)
        self.assertIsNone(call["params"])
        self.assertEqual(
            call["json"],
            {
                "model": "modelo-prueba",
                "messages": MESSAGES,
                "max_completion_tokens": 1000,
                "temperature": 0.2,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "lead_suggestion",
                        "schema": SCHEMA_R132,
                        "strict": True,
                    },
                },
                "store": False,
            },
        )
        self._assert_never_sent(server)
        self._assert_key_only_in_header(server)

    # -- test 32 ---------------------------------------------------------------

    def test_32_request_variants(self):
        """Test 32 (R91): the token key, the answer format, temperature and
        ``store`` follow the provider's settings."""
        with fake_http_server() as server:
            self.ph.openai_token_field = "max_tokens"
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._schema_request())
            body = server.calls[-1]["json"]
            self.assertEqual(body["max_tokens"], 1000)
            self.assertNotIn("max_completion_tokens", body)

            self.ph.openai_response_format = "json_object"
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._schema_request())
            self.assertEqual(
                server.calls[-1]["json"]["response_format"], {"type": "json_object"}
            )

            self.ph.openai_response_format = "none"
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._schema_request())
            self.assertNotIn("response_format", server.calls[-1]["json"])

            self.ph.openai_response_format = "json_schema"
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._request())
            self.assertNotIn("response_format", server.calls[-1]["json"])

            self.ph.write({"send_temperature": False, "openai_store_false": False})
            server.add("POST", CHAT_URL, body=openai_answer())
            self._generate(self._request())
            self.assertEqual(
                server.calls[-1]["json"],
                {"model": "modelo-prueba", "messages": MESSAGES, "max_tokens": 1000},
            )
        self.assertEqual(len(server.calls), 5)
        self._assert_never_sent(server)
        self._assert_key_only_in_header(server)

    # -- test 33 ---------------------------------------------------------------

    def test_33_answer(self):
        """Test 33 (R92, R15): text, token counts and finish reason; without
        ``usage``, estimates."""
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=openai_answer())
            result = self._generate()
            server.add("POST", CHAT_URL, body=openai_answer(usage=False))
            estimated = self._generate()
            server.add("POST", CHAT_URL, body=openai_answer(finish_reason="length"))
            cut = self._generate()
        self.assertEqual(
            (
                result.text,
                result.input_tokens,
                result.output_tokens,
                result.finish_reason,
                result.tokens_estimated,
            ),
            ("Hola", 812, 154, "stop", False),
        )
        log = result.log.sudo()
        self.assertEqual(
            (log.status, log.input_tokens, log.output_tokens), ("ok", 812, 154)
        )
        self.assertEqual(
            (
                estimated.input_tokens,
                estimated.output_tokens,
                estimated.tokens_estimated,
            ),
            (1, 1, True),
        )
        self.assertEqual(cut.finish_reason, "length")

    # -- test 34 ---------------------------------------------------------------

    def test_34_special_answers(self):
        """Test 34 (R93, R14): refusal, tool calls, content filter, no
        choices."""
        tool_calls = [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "x", "arguments": "{}"},
            }
        ]
        cases = (
            (
                openai_answer(content=None, refusal="No puedo ayudar con eso."),
                "refused",
            ),
            (openai_answer(content=None, tool_calls=tool_calls), "tool_call"),
            (
                openai_answer(
                    content=None,
                    finish_reason="tool_calls",
                    tool_calls=tool_calls,
                    refusal="No puedo ayudar con eso.",
                ),
                "tool_call",
            ),
            (
                openai_answer(
                    content=None,
                    function_call={"name": "x", "arguments": "{}"},
                    finish_reason="function_call",
                ),
                "tool_call",
            ),
            (openai_answer(finish_reason="tool_calls"), "tool_call"),
            (openai_answer(content="", finish_reason="content_filter"), "filtered"),
            (dict(openai_answer(), choices=[]), "bad_response"),
            ({"object": "chat.completion"}, "bad_response"),
            (openai_answer(content=None), "bad_response"),
            (openai_answer(content=["x"]), "bad_response"),
        )
        for body, kind in cases:
            with self.subTest(kind=kind, body=body), fake_http_server() as server:
                server.add("POST", CHAT_URL, body=body)
                error = self._error()
                self.assertEqual(error.kind, kind)
                log = error.log.sudo()
                self.assertEqual((log.status, log.error_kind), ("error", kind))
                self.assertNotIn("No puedo", self._log_text(log))
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, text="no es json")
            self.assertEqual(self._error().kind, "bad_response")

    # -- test 35 ---------------------------------------------------------------

    def test_35_auth_error_hides_key(self):
        """Test 35 (R94, R95, R17): a 401 that repeats the key. Neither the
        notification, nor the exception, nor the log row, nor the server's log
        has the key or the service's own message."""
        es = self.env(context=dict(self.env.context, lang="es_ES"))
        body = {
            "error": {
                "message": f"Incorrect API key provided: {KEY}",
                "type": "invalid_request_error",
                "param": None,
                "code": "invalid_api_key",
            }
        }
        with self.assertLogs(level=logging.DEBUG) as captured:
            logging.getLogger("odoo").debug("start")
            with fake_http_server() as server:
                server.add("POST", CHAT_URL, status=401, body=body)
                error = self._error()
                server.add("GET", MODELS_URL, status=401, body=body)
                params = self._test_connection()
        self.assertEqual(error.kind, "auth")
        log = error.log.sudo()
        self.assertEqual((log.http_status, log.error_code), (401, "invalid_api_key"))
        self.assertEqual(params["type"], "danger")
        self.assertEqual(
            params["message"],
            "El servicio rechazó la clave de acceso. Avise a un administrador.",
        )
        texts = [
            str(error),
            repr(error),
            str(error.args),
            error.user_message(es),
            error.user_message(self.env),
            json.dumps(params),
            self._log_text(log),
            "\n".join(captured.output),
        ]
        texts += [
            self._log_text(row)
            for row in self.env["language.model.request"]
            .sudo()
            .search([("provider_id", "=", self.ph.id)])
        ]
        for text in texts:
            self.assertNotIn("sk-prueba", text)
            self.assertNotIn("Incorrect", text)
        self._assert_key_only_in_header(server)

    def test_35_error_statuses(self):
        """Test 35 (R94): statuses, error codes, and plain-text bodies."""
        cases = (
            (
                429,
                {"error": {"type": "requests", "code": "slow_down"}},
                None,
                "busy",
                "slow_down",
            ),
            (403, None, "Forbidden: sk-prueba-123", "auth", False),
            (
                400,
                {"error": {"type": "invalid_request_error", "code": None}},
                None,
                "config",
                "invalid_request_error",
            ),
            (
                500,
                {"error": {"message": "x", "type": "server_error"}},
                None,
                "server",
                "server_error",
            ),
            (
                503,
                {"error": {"code": "bad code <script>"}},
                None,
                "busy",
                "badcodescript",
            ),
            (
                404,
                {"error": {"code": "model_not_found"}},
                None,
                "config",
                "model_not_found",
            ),
            (413, {"error": {"code": 42, "type": ["x"]}}, None, "config", False),
        )
        for status, body, text, kind, code in cases:
            # R18: start each case without a pause from the earlier ones.
            self.ph.write({"failure_count": 0, "paused_until": False})
            with self.subTest(status=status), fake_http_server() as server:
                server.add("POST", CHAT_URL, status=status, body=body, text=text)
                error = self._error()
                log = error.log.sudo()
                self.assertEqual(error.kind, kind)
                self.assertEqual((log.http_status, log.error_code), (status, code))
                self.assertNotIn("sk-prueba", self._log_text(log))
                self.assertNotIn("sk-prueba", str(error))

    def test_35_key_echoed_as_code(self):
        """R95: an error code that repeats the key is not kept."""
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, status=401, body={"error": {"code": KEY}})
            error = self._error()
        self.assertFalse(error.error_code)
        self.assertNotIn("sk-prueba", self._log_text(error.log))

    def test_35_transport_errors(self):
        """R94, R73: timeouts and connection errors."""
        es = self.env(context=dict(self.env.context, lang="es_ES"))
        with fake_http_server() as server:
            server.add_error("POST", CHAT_URL, requests.exceptions.ReadTimeout("lento"))
            error = self._error()
            self.assertEqual(error.kind, "timeout")
            self.assertEqual(
                error.user_message(es),
                "El modelo no respondió en 60 segundos. Inténtelo de nuevo más tarde.",
            )
            server.add_error(
                "POST", CHAT_URL, requests.exceptions.ConnectionError("rechazada")
            )
            self.assertEqual(self._error().kind, "unreachable")

    def test_35_redirect_not_followed(self):
        """R95, R11: a redirect is not followed, so the key never goes to
        another address; it is a ``config`` error."""
        with fake_http_server() as server:
            server.add(
                "POST",
                CHAT_URL,
                status=307,
                headers={"Location": "https://otro.ejemplo.test/v1/chat/completions"},
            )
            error = self._error()
            server.add(
                "GET",
                MODELS_URL,
                status=302,
                headers={"Location": "https://otro.ejemplo.test/v1/models"},
            )
            params = self._test_connection()
        self.assertEqual((error.kind, error.detail), ("config", "redirect"))
        self.assertEqual(params["type"], "danger")
        self.assertEqual(len(server.calls), 2)
        for call in server.calls:
            self.assertIs(call["allow_redirects"], False)
        self._assert_key_only_in_header(server)
        self.assertNotIn("sk-prueba", str(error))
        self.assertNotIn("sk-prueba", json.dumps(params))

    # -- test 36 ---------------------------------------------------------------

    def test_36_key_needs_https(self):
        """Test 36 (R11, R95): a key is never sent over plain http to another
        machine; without a key the provider is saved and sends no
        ``Authorization`` header."""
        with self.assertRaises(ValidationError):
            self.env["language.model.provider"].create(
                {
                    "name": "Interno",
                    "kind": "openai",
                    "base_url": "http://192.168.1.50:8000/v1",
                    "model_name": "modelo-prueba",
                    "api_key": KEY,
                }
            )
        with self.assertRaises(ValidationError):
            self.ph.base_url = "http://192.168.1.50:8000/v1"
        provider = self.env["language.model.provider"].create(
            {
                "name": "Interno",
                "kind": "openai",
                "base_url": "http://192.168.1.50:8000/v1",
                "model_name": "modelo-prueba",
                "location": "on_premises",
            }
        )
        with fake_http_server() as server:
            server.add(
                "POST",
                "http://192.168.1.50:8000/v1/chat/completions",
                body=openai_answer(),
            )
            provider.with_user(self.u1)._generate(self._request())
        self.assertNotIn("Authorization", server.calls[0]["headers"])

    # -- test 37 ---------------------------------------------------------------

    def test_37_test_connection(self):
        """Test 37 (R96, R16): the model list, with the same headers; the model
        is offered, is not, or the list is not published."""
        listed = {
            "object": "list",
            "data": [
                {
                    "id": "modelo-prueba",
                    "object": "model",
                    "created": 1798725600,
                    "owned_by": "ejemplo",
                }
            ],
        }
        other = {"object": "list", "data": [{"id": "otro-modelo", "object": "model"}]}
        with fake_http_server() as server:
            server.add("GET", MODELS_URL, body=listed)
            success = self._test_connection()
            server.add("GET", MODELS_URL, body=other)
            missing = self._test_connection()
            server.add("GET", MODELS_URL, status=404, body={"error": {"code": "x"}})
            unlisted = self._test_connection()
            server.add("GET", MODELS_URL, status=500)
            failed = self._test_connection()
            server.add("GET", MODELS_URL, body={"object": "list"})
            unreadable = self._test_connection()
        self.assertEqual(
            success,
            dict(
                success,
                type="success",
                message="Conexión correcta; el modelo modelo-prueba está disponible.",
            ),
        )
        self.assertEqual(missing["type"], "warning")
        self.assertEqual(
            missing["message"],
            "Conexión correcta, pero el servicio no ofrece el modelo modelo-prueba.",
        )
        self.assertEqual(unlisted["type"], "warning")
        self.assertEqual(
            unlisted["message"],
            "Conexión correcta, pero el servicio no publica su lista de modelos. "
            "Compruebe el nombre del modelo.",
        )
        self.assertEqual(failed["type"], "danger")
        self.assertEqual(
            failed["message"], "El servicio del modelo devolvió un error (500)."
        )
        self.assertEqual(unreadable["type"], "danger")
        for call in server.calls:
            self.assertEqual(
                call["headers"],
                {
                    "Authorization": f"Bearer {KEY}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            self.assertIsNone(call["json"])
            self.assertEqual(call["timeout"], 60)
            self.assertIs(call["allow_redirects"], False)
        logs = (
            self.env["language.model.request"]
            .sudo()
            .search([("provider_id", "=", self.ph.id)])
        )
        self.assertEqual(set(logs.mapped("purpose")), {"connection_test"})
        self.assertEqual(len(logs), 5)
        self.assertFalse(any(logs.mapped("cost")))
