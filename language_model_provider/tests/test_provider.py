# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import AccessError, ValidationError
from odoo.modules import module as odoo_module
from odoo.tests import Form, tagged

from ..tools.request import LanguageModelError
from .common import (
    LanguageModelCommon,
    catch_language_model_error,
    fake_language_model,
    make_request,
)

TEXT_FIELDS = (
    "purpose",
    "res_model",
    "provider_kind",
    "model_name",
    "reason",
    "error_code",
    "fields_sent",
    "request_hash",
)


@tagged("post_install", "-at_install")
class TestProvider(LanguageModelCommon):
    def _request_5(self, **values):
        vals = {
            "purpose": "test_purpose",
            "res_model": "res.partner",
            "res_id": self.p1.id,
            "system_text": "Sistema",
            "user_text": "Texto con carla@ejemplo.test",
            "fields_sent": ("name",),
            "masked": False,
        }
        vals.update(values)
        return make_request(**vals)

    def _logs(self):
        return self.env["language.model.request"].sudo().search([], order="id")

    def _assert_raises_kind(self, kind, provider, request, user=None):
        error = catch_language_model_error(
            self, provider.with_user(user or self.u1)._generate, request
        )
        self.assertEqual(error.kind, kind)
        return error

    # -- R4 -------------------------------------------------------------------

    def test_02_fake_kind_only_in_tests(self):
        """Test 2 (R4): outside a test the fake kind cannot be created, and an
        existing one cannot be called (``config``)."""
        with patch.object(odoo_module, "current_test", False):
            with self.assertRaisesRegex(ValidationError, "automated tests"):
                self.env["language.model.provider"].create(
                    {
                        "name": "Otra",
                        "kind": "fake",
                        "model_name": "modelo-prueba",
                    }
                )
            with fake_language_model() as fake:
                error = self._assert_raises_kind("config", self.pf, make_request())
            self.assertEqual(fake.requests, [])
            self.assertEqual(error.detail, "kind_unavailable")
            self.assertEqual(error.log.sudo().status, "refused")
            self.assertEqual(error.log.sudo().error_kind, "config")

    def test_02_fake_kind_spanish(self):
        """R4: the kind's label and its error, in Spanish."""
        self.env["ir.module.module"]._load_module_terms(
            ["language_model_provider"], ["es_ES"], overwrite=True
        )
        Provider = self.env["language.model.provider"].with_context(lang="es_ES")
        labels = dict(Provider._fields["kind"]._description_selection(Provider.env))
        self.assertEqual(labels["fake"], "Prueba (sin conexión)")
        with patch.object(odoo_module, "current_test", False):
            with self.assertRaises(ValidationError) as caught:
                Provider.create(
                    {"name": "Otra", "kind": "fake", "model_name": "modelo-prueba"}
                )
        self.assertEqual(
            str(caught.exception.args[0]),
            "Este tipo de proveedor solo existe para las pruebas automáticas.",
        )

    # -- R11 ------------------------------------------------------------------

    def test_03_address_rules(self):
        """Test 3 (R11): the address rules when saving."""
        Provider = self.env["language.model.provider"]
        base = {"name": "Dirección", "kind": "fake", "model_name": "m"}
        with self.assertRaisesRegex(ValidationError, r"only sent over https://"):
            Provider.create(
                dict(base, base_url="http://llm.ejemplo.test/v1", api_key="sk-prueba")
            )
        saved = Provider.create(
            dict(base, base_url="http://127.0.0.1:8000/v1", api_key="sk-prueba")
        )
        self.assertTrue(saved)
        with self.assertRaisesRegex(ValidationError, "user, a password"):
            Provider.create(
                dict(base, base_url="https://usuario:clave@llm.ejemplo.test")
            )
        with self.assertRaisesRegex(ValidationError, "must start with http"):
            Provider.create(dict(base, base_url="ftp://llm.ejemplo.test"))
        with self.assertRaisesRegex(ValidationError, "parameters or a fragment"):
            Provider.create(dict(base, base_url="https://llm.ejemplo.test/v1?x=1"))
        with self.assertRaisesRegex(ValidationError, "parameters or a fragment"):
            Provider.create(dict(base, base_url="https://llm.ejemplo.test/v1#x"))
        # localhost and ::1 may get a key over http; https always may.
        Provider.create(dict(base, base_url="http://localhost:11434", api_key="k"))
        Provider.create(dict(base, base_url="http://[::1]:8000", api_key="k"))
        Provider.create(dict(base, base_url="https://llm.ejemplo.test/v1", api_key="k"))
        # Adding a key later is checked too.
        plain = Provider.create(dict(base, base_url="http://llm.ejemplo.test/v1"))
        with self.assertRaisesRegex(ValidationError, r"only sent over https://"):
            plain.write({"api_key": "sk-prueba"})

    # -- R10 ------------------------------------------------------------------

    def test_04_field_access(self):
        """Test 4 (R10): a plain internal user reads the name, not the address
        or the key, and cannot write."""
        self.pf.write({"api_key": "sk-prueba"})
        pf = self.pf.with_user(self.u1)
        self.assertEqual(pf.name, "Prueba")
        self.assertEqual(pf.model_name, "modelo-prueba")
        with self.assertRaises(AccessError):
            pf.read(["api_key"])
        with self.assertRaises(AccessError):
            pf.read(["base_url"])
        with self.assertRaises(AccessError):
            pf.write({"name": "X"})
        with self.assertRaises(AccessError):
            self.env["language.model.provider"].with_user(self.u1).create(
                {"name": "X", "kind": "fake", "model_name": "m"}
            )

    def test_04_key_never_shown_back(self):
        """R10: the form's key field is always empty; typing in it saves the key."""
        self.pf.api_key_input = "sk-prueba-nueva"
        self.assertEqual(self.pf.api_key, "sk-prueba-nueva")
        self.pf.invalidate_recordset()
        self.assertFalse(self.pf.api_key_input)
        self.assertTrue(self.pf.api_key_set)
        self.pf.action_clear_api_key()
        self.assertFalse(self.pf.api_key)
        self.assertFalse(self.pf.api_key_set)

    def test_04_kind_defaults(self):
        """R10: choosing a kind sets its defaults; the ranges are checked."""
        form = Form(self.env["language.model.provider"].with_user(self.admin))
        form.name = "Nuevo"
        form.kind = "fake"
        form.model_name = "m"
        self.assertEqual(form.base_url, "http://localhost")
        self.assertEqual(form.location, "on_premises")
        self.assertEqual(form.timeout, 60)
        provider = form.save()
        self.assertEqual(provider.max_output_tokens, 1000)
        self.assertEqual(provider.failure_threshold, 3)
        self.assertEqual(provider.pause_minutes, 5)
        self.assertTrue(provider.send_temperature)
        self.assertAlmostEqual(provider.temperature, 0.2)
        self.assertEqual(provider.currency_id, self.env.company.currency_id)
        for field, bad in (
            ("timeout", 4),
            ("timeout", 301),
            ("max_output_tokens", 49),
            ("max_output_tokens", 8001),
            ("temperature", 2.1),
            ("failure_threshold", 0),
            ("pause_minutes", 121),
        ):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                provider.write({field: bad})

    # -- R12, R50, R53 ----------------------------------------------------------

    @freeze_time("2026-12-15 12:00:00")
    def test_05_generate_logs_without_content(self):
        """Test 5 (R12, R50, R53): a call as U1 returns the answer and writes
        one log row, with costs and without any of the texts."""
        request = self._request_5()
        with fake_language_model() as fake:
            fake.answer("Respuesta", input_tokens=100, output_tokens=20)
            result = self.pf.with_user(self.u1)._generate(request)
        self.assertEqual(fake.requests, [request])
        self.assertEqual(result.text, "Respuesta")
        self.assertEqual(result.input_tokens, 100)
        self.assertEqual(result.output_tokens, 20)
        self.assertFalse(result.tokens_estimated)
        self.assertEqual(result.finish_reason, "stop")
        logs = self._logs()
        self.assertEqual(len(logs), 1)
        log = logs
        self.assertEqual(result.log, log)
        self.assertEqual(log.status, "ok")
        self.assertTrue(log.sent)
        self.assertEqual(log.user_id, self.u1)
        self.assertEqual(log.company_id, self.c1)
        self.assertEqual(log.date, datetime(2026, 12, 15, 12, 0, 0))
        self.assertEqual(log.purpose, "test_purpose")
        self.assertEqual((log.res_model, log.res_id), ("res.partner", self.p1.id))
        self.assertEqual(log.provider_id, self.pf)
        self.assertEqual(log.provider_kind, "fake")
        self.assertEqual(log.model_name, "modelo-prueba")
        self.assertEqual(log.location, "on_premises")
        self.assertEqual(log.chars_sent, 35)
        self.assertEqual(log.fields_sent, "name")
        self.assertEqual(log.input_tokens, 100)
        self.assertEqual(log.output_tokens, 20)
        self.assertFalse(log.tokens_estimated)
        self.assertEqual(log.cost_currency_id, self.usd)
        self.assertAlmostEqual(log.cost, 0.000360, places=6)
        self.assertAlmostEqual(log.cost_company, 0.021600, places=6)
        self.assertEqual(len(log.request_hash), 64)
        for name in TEXT_FIELDS:
            value = log[name] or ""
            for word in ("carla", "Texto", "Sistema", "Respuesta"):
                self.assertNotIn(word, value, f"{word} found in {name}")

    @freeze_time("2026-12-15 12:00:00")
    def test_06_estimated_tokens(self):
        """Test 6 (R15): without token counts, estimates."""
        with fake_language_model() as fake:
            fake.answer("Diez letra")
            result = self.pf.with_user(self.u1)._generate(self._request_5())
        self.assertEqual(result.input_tokens, 9)
        self.assertEqual(result.output_tokens, 3)
        self.assertTrue(result.tokens_estimated)
        self.assertEqual(result.log.input_tokens, 9)
        self.assertEqual(result.log.output_tokens, 3)
        self.assertTrue(result.log.tokens_estimated)

    # -- R14 ------------------------------------------------------------------

    def test_10_tool_call_discarded(self):
        """Test 10 (R14): an answer that asks for a tool is discarded."""
        with fake_language_model() as fake:
            fake.answer("Llamar a la herramienta", tool_call=True)
            error = self._assert_raises_kind("tool_call", self.pf, make_request())
        log = error.log.sudo()
        self.assertEqual((log.status, log.error_kind), ("error", "tool_call"))
        self.assertTrue(log.sent)
        self.assertEqual(len(self._logs()), 1)
        self.assertNotIn("herramienta", str(error))

    def test_10_answer_checks(self):
        """R14: empty answers are errors; long answers are cut to 20,000
        characters; ``length`` is passed on."""
        with fake_language_model() as fake:
            fake.answer("   \n ")
            self._assert_raises_kind("bad_response", self.pf, make_request())
            fake.answer("x" * 25000, finish_reason="length")
            result = self.pf.with_user(self.u1)._generate(make_request())
        self.assertEqual(len(result.text), 20000)
        self.assertEqual(result.finish_reason, "length")

    # -- R18 ------------------------------------------------------------------

    def test_11_pause_after_failures(self):
        """Test 11 (R18): three timeouts pause the provider for five minutes."""
        self.pf.write({"failure_threshold": 3, "pause_minutes": 5})
        with fake_language_model() as fake:
            with freeze_time("2026-12-15 10:00:00"):
                for count in (1, 2):
                    fake.fail("timeout")
                    self._assert_raises_kind("timeout", self.pf, make_request())
                    self.assertEqual(self.pf.failure_count, count)
                    self.assertFalse(self.pf.paused_until)
                fake.fail("timeout")
                self._assert_raises_kind("timeout", self.pf, make_request())
            self.assertEqual(self.pf.paused_until, datetime(2026, 12, 15, 10, 5, 0))
            self.assertEqual(self.pf.failure_count, 0)
            received = len(fake.requests)
            with freeze_time("2026-12-15 10:04:59"):
                self.assertTrue(self.pf.pause_notice)
                error = self._assert_raises_kind("paused", self.pf, make_request())
            self.assertEqual(len(fake.requests), received)
            log = error.log.sudo()
            self.assertEqual((log.status, log.error_kind), ("refused", "paused"))
            self.assertFalse(log.sent)
            with freeze_time("2026-12-15 10:05:01"):
                fake.answer("Bien")
                self.pf.with_user(self.u1)._generate(make_request())
                self.pf.invalidate_recordset(["pause_notice"])
                self.assertFalse(self.pf.pause_notice)
            self.assertEqual(self.pf.failure_count, 0)
            for _i in range(2):
                fake.fail("config", http_status=400)
                self._assert_raises_kind("config", self.pf, make_request())
            self.assertEqual(self.pf.failure_count, 0)
            # A success sets the counter back to 0.
            fake.fail("server", http_status=500)
            self._assert_raises_kind("server", self.pf, make_request())
            self.assertEqual(self.pf.failure_count, 1)
            fake.answer("Bien")
            self.pf.with_user(self.u1)._generate(make_request())
            self.assertEqual(self.pf.failure_count, 0)

    def test_11_clear_pause(self):
        """R18: "Remove the pause" is for administrators."""
        self.pf.paused_until = datetime(2099, 1, 1)
        with self.assertRaises(AccessError):
            self.pf.with_user(self.u1).action_clear_pause()
        self.as_admin(self.pf).action_clear_pause()
        self.assertFalse(self.pf.paused_until)

    # -- R12 step 1, R31 --------------------------------------------------------

    def test_13_abroad_needs_transfer_choice(self):
        """Test 13 (R31, R12): a provider abroad needs L2, not ``none``."""
        pa = self.env["language.model.provider"].create(
            {
                "name": "Exterior",
                "kind": "fake",
                "model_name": "modelo-prueba",
                "location": "abroad",
                "company_ids": [(6, 0, self.c1.ids)],
            }
        )
        with fake_language_model() as fake:
            with self.assertRaises(LanguageModelError):
                pa._check_usable(self.c1)
            error = self._assert_raises_kind("not_allowed", pa, make_request())
            log = error.log.sudo()
            self.assertEqual((log.status, log.error_kind), ("refused", "not_allowed"))
            self.assertFalse(log.sent)
            self.c1.language_model_transfer_basis = "none"
            self._assert_raises_kind("not_allowed", pa, make_request())
            self.c1.language_model_transfer_basis = "precontractual"
            self.assertTrue(pa._check_usable(self.c1))
            fake.answer("Enviado")
            pa.with_user(self.u1)._generate(make_request())
        self.assertEqual(len(fake.requests), 1)

    def test_13_other_checks_of_step_1(self):
        """R12 step 1: inactive provider, other company, switch off."""
        with fake_language_model() as fake:
            self.pf.company_ids = self.c2
            self._assert_raises_kind("not_allowed", self.pf, make_request())
            self.pf.company_ids = self.c1
            self.c1.language_model_enabled = False
            self._assert_raises_kind("not_allowed", self.pf, make_request())
            self.c1.language_model_enabled = True
            self.pf.active = False
            self._assert_raises_kind("not_allowed", self.pf, make_request())
        self.assertEqual(fake.requests, [])

    # -- R16 ------------------------------------------------------------------

    def test_18_test_connection(self):
        """Test 18 (R16): "Test connection" works with the request limit
        reached, and writes one log row."""
        self.c1.language_model_monthly_requests = 1
        self.make_log(datetime.now())
        with fake_language_model() as fake:
            fake.answer("ok")
            action = (
                self.as_admin(self.pf).with_company(self.c1).action_test_connection()
            )
        self.assertEqual(fake.connection_tests, 1)
        self.assertEqual(fake.requests, [])
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "success")
        log = self._logs().filtered(lambda r: r.purpose == "connection_test")
        self.assertEqual(len(log), 1)
        self.assertTrue(log.sent)
        self.assertEqual(log.cost, 0)
        self.assertEqual(log.input_tokens, 0)
        self.assertEqual(log.status, "ok")
        # A failing test shows the error, and logs it.
        with fake_language_model() as fake:
            fake.fail("unreachable")
            action = (
                self.as_admin(self.pf).with_company(self.c1).action_test_connection()
            )
        self.assertEqual(action["params"]["type"], "danger")
        self.assertIn("Prueba", action["params"]["message"])
        with self.assertRaises(AccessError):
            self.pf.with_user(self.u1).action_test_connection()

    # -- R51 ------------------------------------------------------------------

    def test_51_log_without_call(self):
        """R51: rows that features write without calling."""
        request = make_request(user_text="Contenido privado", fields_sent=("name",))
        log = self.pf.with_user(self.u1)._log_without_call(
            request, "excluded", reason="excluded"
        )
        self.assertEqual(log.status, "excluded")
        self.assertEqual(log.reason, "excluded")
        self.assertFalse(log.sent)
        self.assertEqual(log.chars_sent, 0)
        self.assertEqual(log.cost, 0)
        self.assertEqual(log.user_id, self.u1)
        log = self.pf.with_user(self.u1)._log_without_call(
            make_request(request_hash="a" * 64), "cache"
        )
        self.assertEqual(log.request_hash, "a" * 64)
        with self.assertRaises(ValueError):
            self.pf._log_without_call(request, "ok")
