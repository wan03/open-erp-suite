# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 20 to 26 of spec crm_lead_suggestion (step 2a), with the fake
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
    SCHEMA_R132,
    TAGS_URL,
    VERSION_URL,
    OllamaCommon,
    ollama_answer,
)
from .fake_server import fake_http_server

# R71: keys a request to Ollama never has.
NEVER_SENT = ("tools", "think", "images", "template", "raw", "context")


@tagged("post_install", "-at_install")
class TestOllama(OllamaCommon):
    def _generate(self, request=None, user=None):
        request = request or make_request(system_text="S", user_text="U")
        return self.po.with_user(user or self.u1)._generate(request)

    def _error(self, request=None):
        request = request or make_request(system_text="S", user_text="U")
        return catch_language_model_error(
            self, self.po.with_user(self.u1)._generate, request
        )

    def _log_text(self, log):
        """Every stored value of a log row, as one text."""
        values = log.sudo().read()[0]
        return json.dumps(values, default=str)

    def _assert_never_sent(self, server):
        for call in server.calls:
            body = call["json"] or {}
            for key in NEVER_SENT:
                self.assertNotIn(key, body)
            for message in body.get("messages", []):
                self.assertEqual(set(message), {"role", "content"})

    # -- test 20 ---------------------------------------------------------------

    def test_20_kind_defaults(self):
        """Test 20 (R70): choosing the kind sets its defaults; the key field is
        not on the form for this kind. Nothing is sent (R1)."""
        with fake_http_server() as server:
            form = Form(self.env["language.model.provider"].with_user(self.admin))
            form.name = "Servidor"
            self.assertFalse(form._get_modifier("api_key_input", "invisible"))
            form.kind = "ollama"
            self.assertEqual(form.base_url, "http://localhost:11434")
            self.assertEqual(form.location, "on_premises")
            self.assertEqual(form.timeout, 120)
            self.assertEqual(form.price_input, 0)
            self.assertEqual(form.price_output, 0)
            self.assertEqual(form.ollama_num_ctx, 8192)
            self.assertFalse(form.ollama_keep_alive)
            self.assertTrue(form._get_modifier("api_key_input", "invisible"))
            self.assertFalse(form._get_modifier("ollama_num_ctx", "invisible"))
            form.model_name = "llama3.2"
            provider = form.save()
        self.assertEqual(server.calls, [])
        self.assertEqual(provider.kind, "ollama")
        self.assertEqual(provider.timeout, 120)
        # The kind's defaults also apply to a provider created without the form.
        self.assertEqual(
            (self.po.location, self.po.timeout, self.po.ollama_num_ctx),
            ("on_premises", 120, 8192),
        )

    def test_20_extra_fields_only_for_kind(self):
        """R70: the extra fields are on the form only for this kind."""
        form = Form(self.env["language.model.provider"].with_user(self.admin))
        form.kind = "fake"
        self.assertTrue(form._get_modifier("ollama_num_ctx", "invisible"))
        self.assertTrue(form._get_modifier("ollama_keep_alive", "invisible"))

    def test_20_installation_sends_nothing(self):
        """R1: the module has no scheduled action."""
        crons = self.env["ir.model.data"].search(
            [
                ("module", "=", "language_model_provider_ollama"),
                ("model", "=", "ir.cron"),
            ]
        )
        self.assertFalse(crons)

    # -- test 21 ---------------------------------------------------------------

    def test_21_request(self):
        """Test 21 (R71, R13): one POST to ``/api/chat`` with exactly the body of
        the spec, the provider's timeout and no redirects."""
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=ollama_answer())
            self._generate(
                make_request(system_text="S", user_text="U", json_schema=SCHEMA_R132)
            )
        self.assertEqual(len(server.calls), 1)
        call = server.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], CHAT_URL)
        self.assertEqual(call["timeout"], 120)
        self.assertIs(call["allow_redirects"], False)
        self.assertEqual(call["headers"].get("Content-Type"), "application/json")
        self.assertNotIn("Authorization", call["headers"])
        self.assertEqual(
            call["json"],
            {
                "model": "llama3.2",
                "messages": [
                    {"role": "system", "content": "S"},
                    {"role": "user", "content": "U"},
                ],
                "stream": False,
                "format": SCHEMA_R132,
                "options": {"temperature": 0.2, "num_predict": 1000, "num_ctx": 8192},
            },
        )
        self._assert_never_sent(server)

    def test_21_request_variants(self):
        """Test 21 (R71): without temperature, context size or schema; with
        ``keep_alive``."""
        self.po.write({"send_temperature": False, "ollama_num_ctx": 0})
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=ollama_answer())
            self._generate()
            self.po.ollama_keep_alive = "10m"
            server.add("POST", CHAT_URL, body=ollama_answer())
            self._generate()
        messages = [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "U"},
        ]
        self.assertEqual(
            server.calls[0]["json"],
            {
                "model": "llama3.2",
                "messages": messages,
                "stream": False,
                "options": {"num_predict": 1000},
            },
        )
        self.assertEqual(
            server.calls[1]["json"],
            {
                "model": "llama3.2",
                "messages": messages,
                "stream": False,
                "options": {"num_predict": 1000},
                "keep_alive": "10m",
            },
        )
        self._assert_never_sent(server)

    def test_21_key_never_sent(self):
        """R70: a key saved on an Ollama provider is never sent."""
        self.po.api_key = "clave-prueba-789"
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=ollama_answer())
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add("GET", TAGS_URL, body={"models": []})
            self._generate()
            self.po.with_user(self.admin).action_test_connection()
        self.assertEqual(len(server.calls), 3)
        for call in server.calls:
            self.assertNotIn("Authorization", call["headers"])
            self.assertNotIn("clave-prueba", json.dumps(call, default=str))

    # -- test 22 ---------------------------------------------------------------

    def test_r11_saved_key_does_not_block_a_local_address(self):
        """R11, R70: a key saved before the kind was changed is never sent, so
        it does not block an http:// address of the business's network. It
        blocks it again if the kind goes back to one that sends keys."""
        provider = self.po.sudo()
        provider.write({"base_url": "https://localhost:11434", "api_key": "clave"})
        provider.base_url = "http://ollama.ejemplo.test:11434"
        self.assertIsNone(provider._address_problem())
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            provider.kind = "fake"

    def test_22_answer(self):
        """Test 22 (R72): text, token counts and finish reason; the model's
        reasoning text is ignored and stored nowhere."""
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=ollama_answer())
            result = self._generate()
            server.add("POST", CHAT_URL, body=ollama_answer(done_reason="length"))
            result_length = self._generate()
            thinking = ollama_answer()
            thinking["message"]["thinking"] = "pensamiento"
            server.add("POST", CHAT_URL, body=thinking)
            result_thinking = self._generate()
        self.assertEqual(
            (
                result.text,
                result.input_tokens,
                result.output_tokens,
                result.finish_reason,
                result.tokens_estimated,
            ),
            ("Hola", 26, 298, "stop", False),
        )
        self.assertEqual(result.log.sudo().status, "ok")
        self.assertEqual(result.log.sudo().input_tokens, 26)
        self.assertEqual(result_length.finish_reason, "length")
        self.assertEqual(result_thinking.text, "Hola")
        self.assertNotIn("pensamiento", self._log_text(result_thinking.log))
        self.assertNotIn("pensamiento", repr(result_thinking))

    def test_22_answer_without_counts(self):
        """R72, R15: counts may be absent; the log then uses estimates."""
        answer = ollama_answer()
        del answer["prompt_eval_count"]
        del answer["eval_count"]
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=answer)
            result = self._generate()
        self.assertEqual(
            (result.input_tokens, result.output_tokens, result.tokens_estimated),
            (1, 1, True),
        )

    # -- test 23 ---------------------------------------------------------------

    def test_23_tool_call(self):
        """Test 23 (R72, R14): an answer asking for a tool is discarded."""
        answer = ollama_answer(content="")
        answer["message"]["tool_calls"] = [{"function": {"name": "x", "arguments": {}}}]
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, body=answer)
            error = self._error()
        self.assertEqual(error.kind, "tool_call")
        self.assertEqual(error.log.sudo().error_kind, "tool_call")
        self.assertTrue(error.log.sudo().sent)

    # -- test 24 ---------------------------------------------------------------

    def test_24_bad_answers(self):
        """Test 24 (R72): answers that cannot be read."""
        bodies = (
            {"text": "no es json"},
            {"body": {"message": {"content": "x"}, "done": False}},
            {"body": {"message": {"content": "x"}}},
            {"body": {"message": {"role": "assistant"}, "done": True}},
            {"body": {"message": "x", "done": True}},
            {"body": [1, 2]},
        )
        for values in bodies:
            with self.subTest(values=values), fake_http_server() as server:
                server.add("POST", CHAT_URL, **values)
                error = self._error()
                self.assertEqual(error.kind, "bad_response")
                self.assertEqual(error.log.sudo().status, "error")

    # -- test 25 ---------------------------------------------------------------

    def test_25_errors(self):
        """Test 25 (R73, R17): HTTP statuses and transport errors; Ollama's own
        error text is kept nowhere."""
        es = self.env(context=dict(self.env.context, lang="es_ES"))
        with fake_http_server() as server:
            server.add(
                "POST",
                CHAT_URL,
                status=404,
                body={"error": "model 'llama3.2' not found"},
            )
            error = self._error()
        self.assertEqual(error.kind, "config")
        self.assertEqual(
            error.user_message(es),
            "La configuración del proveedor no es válida: el servicio no encontró "
            "el modelo.",
        )
        log = error.log.sudo()
        self.assertEqual(log.http_status, 404)
        self.assertFalse(log.error_code)
        self.assertNotIn("not found", self._log_text(log))
        self.assertNotIn("not found", str(error))
        self.assertNotIn("not found", error.user_message(es))

        for status, kind in (
            (503, "busy"),
            (500, "server"),
            (429, "busy"),
            (401, "auth"),
            (400, "config"),
            (413, "config"),
        ):
            # R18: start each case without a pause from the earlier ones.
            self.po.write({"failure_count": 0, "paused_until": False})
            with self.subTest(status=status), fake_http_server() as server:
                server.add("POST", CHAT_URL, status=status, body={"error": "fallo"})
                error = self._error()
                self.assertEqual(error.kind, kind)
                self.assertEqual(error.log.sudo().http_status, status)
                self.assertNotIn("fallo", self._log_text(error.log))

        with fake_http_server() as server:
            server.add_error("POST", CHAT_URL, requests.exceptions.ReadTimeout("lento"))
            error = self._error()
        self.assertEqual(error.kind, "timeout")
        self.assertEqual(
            error.user_message(es),
            "El modelo no respondió en 120 segundos. Inténtelo de nuevo más tarde.",
        )
        with fake_http_server() as server:
            server.add_error(
                "POST", CHAT_URL, requests.exceptions.ConnectionError("rechazada")
            )
            error = self._error()
        self.assertEqual(error.kind, "unreachable")
        self.assertEqual(
            error.user_message(es),
            "No se pudo conectar con el servicio del modelo (Servidor local).",
        )

    def test_25_redirect(self):
        """Test 25 (R73, R11): a redirect is a ``config`` error and is not
        followed: one HTTP call only."""
        with fake_http_server() as server:
            server.add(
                "POST",
                CHAT_URL,
                status=302,
                headers={"Location": "http://otro.ejemplo.test/api/chat"},
            )
            error = self._error()
        self.assertEqual(error.kind, "config")
        self.assertEqual(error.detail, "redirect")
        self.assertEqual(len(server.calls), 1)
        self.assertIs(server.calls[0]["allow_redirects"], False)

    def test_25_failures_pause(self):
        """R18: failures of the server count towards the pause."""
        self.po.failure_threshold = 2
        with fake_http_server() as server:
            server.add("POST", CHAT_URL, status=500)
            server.add("POST", CHAT_URL, status=503)
            self.assertEqual(self._error().kind, "server")
            self.assertEqual(self._error().kind, "busy")
            self.assertEqual(self._error().kind, "paused")
        self.assertEqual(len(server.calls), 2)

    def test_25_nothing_logged(self):
        """R17: the server's error text reaches no log of the server either."""
        with self.assertLogs("odoo", level=logging.DEBUG) as captured:
            logging.getLogger("odoo").debug("start")
            with fake_http_server() as server:
                server.add("POST", CHAT_URL, status=404, body={"error": "secreto"})
                self._error()
        self.assertNotIn("secreto", "\n".join(captured.output))

    # -- test 26 ---------------------------------------------------------------

    def _test_connection(self):
        action = (
            self.po.with_user(self.admin)
            .with_context(lang="es_ES")
            .action_test_connection()
        )
        self.assertEqual(action["tag"], "display_notification")
        return action["params"]

    def test_26_test_connection(self):
        """Test 26 (R74, R16): version, then the models; the model is
        available."""
        with fake_http_server() as server:
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add(
                "GET",
                TAGS_URL,
                body={
                    "models": [{"name": "llama3.2:latest", "model": "llama3.2:latest"}]
                },
            )
            params = self._test_connection()
        self.assertEqual(params["type"], "success")
        self.assertEqual(
            params["message"],
            "Conexión correcta. Ollama 0.5.1; el modelo llama3.2 está disponible.",
        )
        self.assertEqual([call["method"] for call in server.calls], ["GET", "GET"])
        for call in server.calls:
            self.assertIsNone(call["json"])
            self.assertEqual(call["timeout"], 120)
            self.assertIs(call["allow_redirects"], False)
        log = (
            self.env["language.model.request"]
            .sudo()
            .search([("provider_id", "=", self.po.id)])
        )
        self.assertEqual(
            (log.purpose, log.status, log.sent, log.cost),
            ("connection_test", "ok", True, 0),
        )

    def test_26_model_names(self):
        """R74: a model named with its tag matches exactly."""
        self.po.model_name = "llama3.2:1b"
        with fake_http_server() as server:
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add(
                "GET",
                TAGS_URL,
                body={"models": [{"name": "llama3.2:latest", "model": "x"}]},
            )
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add(
                "GET",
                TAGS_URL,
                body={"models": [{"name": "x", "model": "llama3.2:1b"}]},
            )
            self.assertEqual(self._test_connection()["type"], "warning")
            self.assertEqual(self._test_connection()["type"], "success")

    def test_26_model_missing(self):
        """Test 26 (R74): the server does not have the model."""
        with fake_http_server() as server:
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add(
                "GET",
                TAGS_URL,
                body={
                    "models": [{"name": "mistral:latest", "model": "mistral:latest"}]
                },
            )
            params = self._test_connection()
        self.assertEqual(params["type"], "warning")
        self.assertEqual(
            params["message"],
            "Conexión correcta, pero el modelo llama3.2 no está instalado en el "
            "servidor.",
        )

    def test_26_connection_error(self):
        """Test 26 (R74, R17): a connection error, and an unreadable answer."""
        with fake_http_server() as server:
            server.add_error(
                "GET", VERSION_URL, requests.exceptions.ConnectionError("rechazada")
            )
            params = self._test_connection()
            server.add("GET", VERSION_URL, text="no es json")
            params_bad = self._test_connection()
        self.assertEqual(params["type"], "danger")
        self.assertEqual(
            params["message"],
            "No se pudo conectar con el servicio del modelo (Servidor local).",
        )
        self.assertEqual(params_bad["type"], "danger")
        self.assertEqual(
            params_bad["message"], "La respuesta del modelo no se pudo leer."
        )
