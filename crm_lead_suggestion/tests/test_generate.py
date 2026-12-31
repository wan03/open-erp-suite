# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json
from unittest.mock import patch

from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.language_model_provider.tests.common import fake_language_model

from ..models import prompt
from .common import (
    ANSWER1,
    ANSWER1_DATA,
    ANSWER1_STORED,
    ANSWER1_TOKENS,
    DEFAULT_FIELDS_SENT,
    SuggestionCommon,
)

PAY_REPLY = "Pague aquí: https://pagos.ejemplo.test/pagar <b>ya</b>"
PAY_HTML = "<p>Pague aquí: https://pagos.ejemplo.test/pagar &lt;b&gt;ya&lt;/b&gt;</p>"
EXCLUDED = (
    "Este contacto pidió no ser procesado con modelos de lenguaje. No se envió nada."
)


@tagged("post_install", "-at_install")
class TestGenerate(SuggestionCommon):
    # -- R110 -------------------------------------------------------------------

    def _page_in_arch(self, user):
        arch = (
            self.env["crm.lead"]
            .with_user(user)
            .with_context(allowed_company_ids=user.company_ids.ids)
            .get_view(view_type="form")["arch"]
        )
        return bool(etree.fromstring(arch).xpath("//page[@name='lead_suggestion']"))

    def test_42_where_it_appears(self):
        """R110, R123 (test 42): the page is shown on O1 to U1, not on a lead,
        not to U3, not when C1 turns it off; U3 cannot call the button."""
        self.assertTrue(self._page_in_arch(self.u1))
        self.assertFalse(self._page_in_arch(self.u3))
        self.assertTrue(self.lead_as(self.u1).suggestion_visible)
        lead = self._make_opportunity(self.c1, type="lead", name="Contacto nuevo")
        self.assertFalse(self.lead_as(self.u1, lead).suggestion_visible)
        with self.assertRaises(AccessError):
            self.lead_as(self.u1, lead).action_suggestion_generate()
        self.o1.user_id = self.u3
        self.assertFalse(self.lead_as(self.u3).suggestion_visible)
        with self.assertRaises(AccessError):
            self.lead_as(self.u3).action_suggestion_generate()
        with self.assertRaises(AccessError):
            self.lead_as(self.u3).action_suggestion_preview()
        self.o1.user_id = self.u1
        self.as_admin(self.c1).write({"lead_suggestion_enabled": False})
        self.assertFalse(self.lead_as(self.u1).suggestion_visible)
        with self.assertRaises(AccessError):
            self.lead_as(self.u1).action_suggestion_generate()

    def test_51_other_company(self):
        """R5, R110 (test 51): O2 on C2, where the suggestions are off."""
        self.u1.write(
            {"company_ids": [Command.link(self.c2.id)], "company_id": self.c1.id}
        )
        o2 = self.o1.copy({"company_id": self.c2.id})
        lead = o2.with_user(self.u1).with_context(
            allowed_company_ids=[self.c2.id, self.c1.id]
        )
        self.assertFalse(lead.suggestion_visible)
        with self.assertRaises(AccessError):
            lead.action_suggestion_generate()

    # -- R113 steps 3 and 4 -----------------------------------------------------

    def _assert_refused(self, action, message, reason, fake):
        self.assertNotification(action, "warning", message)
        self.assertEqual(fake.requests, [])
        log = self.logs()[-1:]
        self.assertEqual(log.status, "excluded")
        self.assertEqual(log.reason, reason)
        self.assertFalse(log.sent)
        self.assertFalse(self.suggestions())

    def test_48_excluded_contact(self):
        """R113, R33 (test 48): an excluded contact: nothing is sent."""
        self.p0.language_model_excluded = True
        action, fake = self.generate(answer=None)
        self._assert_refused(action, EXCLUDED, "excluded", fake)

    def test_48_mailing_optout(self):
        """R113 (test 48): the e-mail opt-out list blocks, unless the setting is
        off."""
        self.env["mail.blacklist"].sudo()._add("carla@ejemplo.test")
        self.o1.invalidate_recordset()
        action, fake = self.generate(answer=None)
        self._assert_refused(action, EXCLUDED, "mailing_optout", fake)
        self.c1.lead_suggestion_mailing_optout = False
        action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)

    def test_49_consent(self):
        """R113, R35 (test 49): L1 "consent" needs the contact's consent."""
        self.as_admin(self.c1).write({"language_model_personal_data_basis": "consent"})
        action, fake = self.generate(answer=None)
        self._assert_refused(
            action,
            "El contacto no ha dado su consentimiento. No se envió nada.",
            "no_consent",
            fake,
        )
        self.p1.with_user(self.admin).action_language_model_consent_register()
        action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)

    def test_50_transfer(self):
        """R113, R31 (test 50): a provider abroad needs the transfer basis."""
        pa = self.pf.copy({"name": "Externo", "location": "abroad"})
        self.as_admin(self.c1).write(
            {
                "language_model_transfer_basis": "consent",
                "lead_suggestion_provider_id": pa.id,
            }
        )
        action, fake = self.generate(answer=None)
        self._assert_refused(
            action,
            "El contacto no autorizó el envío de sus datos a otro país. "
            "No se envió nada.",
            "transfer_no_consent",
            fake,
        )
        self.as_admin(self.c1).write(
            {"language_model_transfer_basis": "precontractual"}
        )
        action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)

    def test_113_transfer_not_allowed(self):
        """R113: a provider abroad when the company sends nothing abroad."""
        pa = self.pf.copy({"name": "Externo", "location": "abroad"})
        self.as_admin(self.c1).write(
            {
                "language_model_transfer_basis": "precontractual",
                "lead_suggestion_provider_id": pa.id,
            }
        )
        # Changed afterwards: the settings no longer allow it.
        self.c1.sudo().language_model_transfer_basis = "none"
        action, fake = self.generate(answer=None)
        self._assert_refused(
            action,
            "Su empresa no permite enviar datos a servicios en otro país.",
            "transfer_not_allowed",
            fake,
        )

    # -- generating ---------------------------------------------------------------

    @freeze_time("2026-12-31 09:00:00")
    def test_52_generate(self):
        """R113, R117, R133, R150, R114 (test 52): one suggestion, unmasked,
        with its log row."""
        action, fake = self.generate()
        self.assertNotification(action, "success", "Sugerencias listas.")
        self.assertEqual(action["params"]["next"]["tag"], "soft_reload")
        suggestion = self.suggestions()
        self.assertEqual(len(suggestion), 1)
        for key, text in ANSWER1_STORED.items():
            self.assertEqual(suggestion[key], text)
        self.assertEqual(suggestion.user_id, self.u1)
        self.assertEqual(suggestion.provider_id, self.pf)
        self.assertEqual(suggestion.model_name, "modelo-prueba")
        self.assertEqual(suggestion.prompt_version, 1)
        self.assertEqual(suggestion.reply_lang, "es")
        self.assertEqual(suggestion.company_id, self.c1)
        self.assertEqual(str(suggestion.date), "2026-12-31 09:00:00")
        log = suggestion.request_log_id
        self.assertEqual(log, self.logs())
        self.assertEqual(log.status, "ok")
        self.assertEqual(log.input_tokens, 812)
        self.assertEqual(log.output_tokens, 154)
        self.assertEqual(log.message_count, 2)
        self.assertTrue(log.masked)
        self.assertEqual(log.fields_sent, DEFAULT_FIELDS_SENT)
        self.assertEqual(log.user_id, self.u1)
        self.assertEqual(log.request_hash, suggestion.input_hash)
        [request] = fake.requests
        self.assertEqual(request.json_schema, prompt.JSON_SCHEMA)
        self.assertEqual(request.schema_name, "lead_suggestion")
        lead = self.lead_as(self.u1)
        self.assertEqual(lead.suggestion_id, suggestion)
        self.assertEqual(lead.suggestion_next_step, ANSWER1_STORED["next_step"])
        self.assertFalse(lead.suggestion_stale)
        self.assertEqual(
            lead.suggestion_header,
            "Texto generado automáticamente por modelo-prueba (Prueba) el "
            "31/12/2026 09:00. Revíselo antes de usarlo.",
        )

    def test_151_no_suggestion_yet(self):
        """R151: the line shown before the first suggestion."""
        self.assertEqual(
            self.lead_as(self.u1).suggestion_header,
            "Aún no hay sugerencias para esta oportunidad.",
        )

    def test_53_unusable_answers(self):
        """R133 (test 53): answers that store nothing, and their log row."""
        cases = (
            ("texto libre", "stop", "bad_response"),
            ('{"next_step": "x"}', "stop", "bad_response"),
            ('["a", "b"]', "stop", "bad_response"),
            ('{"next_step": "a", "summary": "b", "reply": 3}', "stop", "bad_response"),
            ('{"next_step": "a", "summary": "b", "reply": "c', "length", "truncated"),
        )
        messages = {
            "bad_response": "La respuesta del modelo no se pudo leer.",
            "truncated": "La respuesta del modelo quedó incompleta. Pida a un "
            "administrador que aumente el máximo de tokens.",
        }
        for answer, finish_reason, kind in cases:
            with self.subTest(answer=answer):
                action, fake = self.generate(answer=answer, finish_reason=finish_reason)
                self.assertNotification(action, "warning", messages[kind])
                self.assertEqual(len(fake.requests), 1)
                log = self.logs()[-1]
                self.assertEqual(log.status, "error")
                self.assertEqual(log.error_kind, kind)
                self.assertTrue(log.sent)
                self.assertFalse(self.suggestions())

    def test_53_fenced_and_long(self):
        """R133 (test 53): a fenced answer is read; a long text is cut."""
        action, _fake = self.generate(answer=f"```json\n{ANSWER1}\n```")
        self.assertNotification(action, "success")
        suggestion = self.suggestions()
        self.assertEqual(suggestion.next_step, ANSWER1_STORED["next_step"])
        suggestion.unlink()
        answer = dict(ANSWER1_DATA, summary="  " + "s" * 5000 + "  ", extra="x")
        action, _fake = self.generate(answer=json.dumps(answer))
        self.assertNotification(action, "success")
        self.assertEqual(self.suggestions().summary, "s" * 4000)

    def test_54_reuse_and_stale(self):
        """R137, R138 (test 54): unchanged data reuses the suggestion; new data
        makes it stale and the button sends again."""
        with freeze_time("2026-12-31 09:00:00"):
            self.generate()
        first = self.suggestions()
        with freeze_time("2026-12-31 09:30:00"):
            action, fake = self.generate(answer=None)
        self.assertNotification(
            action,
            "info",
            "Los datos no cambiaron desde la última sugerencia; se muestra la misma.",
        )
        self.assertEqual(fake.requests, [])
        self.assertEqual(self.suggestions(), first)
        log = self.logs()[-1]
        self.assertEqual(log.status, "cache")
        self.assertFalse(log.sent)
        self.assertEqual(log.request_hash, first.input_hash)
        # A new customer e-mail.
        self._post(
            self.o1,
            "<p>¿Tienen fecha para la visita?</p>",
            "email",
            self.p1,
            "2026-12-31 09:40:00",
        )
        lead = self.lead_as(self.u1)
        lead.invalidate_recordset()
        self.assertTrue(lead.suggestion_stale)
        with freeze_time("2026-12-31 09:45:00"):
            action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)
        second = self.suggestions() - first
        self.assertEqual(len(second), 1)
        lead.invalidate_recordset()
        self.assertEqual(lead.suggestion_id, second)
        self.assertFalse(lead.suggestion_stale)
        # 31 days later, unchanged data: sent again.
        with freeze_time("2027-01-31 09:46:00"):
            action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)

    def test_137_reuse_days_zero(self):
        """R137: with 0 days, an answer is never reused."""
        self.c1.lead_suggestion_reuse_days = 0
        self.generate()
        action, fake = self.generate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(len(self.suggestions()), 2)

    def test_55_regenerate(self):
        """R137 (test 55): "Generate again" sends with unchanged data only when
        allowed."""
        self.generate()
        lead = self.lead_as(self.u1)
        self.assertFalse(lead.suggestion_can_regenerate)
        with self.assertRaises(UserError):
            lead.action_suggestion_regenerate()
        self.c1.lead_suggestion_allow_regenerate = True
        lead.invalidate_recordset()
        self.assertTrue(lead.suggestion_can_regenerate)
        with fake_language_model() as fake:
            fake.answer(ANSWER1, **ANSWER1_TOKENS)
            action = lead.action_suggestion_regenerate()
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(len(self.suggestions()), 2)

    def test_56_lock(self):
        """R113 (test 56): a generation already running for the lead."""
        logs_before = self.env["language.model.request"].search_count([])
        model = type(self.env["crm.lead"])
        with patch.object(model, "_suggestion_try_lock", return_value=False):
            action, fake = self.generate(answer=None)
        self.assertNotification(
            action,
            "warning",
            "Ya se están generando sugerencias para esta oportunidad.",
        )
        self.assertEqual(fake.requests, [])
        self.assertEqual(
            self.env["language.model.request"].search_count([]), logs_before
        )
        self.assertTrue(self.lead_as(self.u1)._suggestion_try_lock())

    def test_57_timeout_and_pause(self):
        """R117, R157, R18 (test 57): a failure keeps the previous suggestion
        and its log row; three failures pause the provider."""
        self.generate()
        first = self.suggestions()
        for attempt in range(3):
            # Different data each time, so that nothing is reused.
            self.o1.probability = 50 + attempt
            with fake_language_model() as fake:
                fake.fail("timeout")
                action = self.lead_as(self.u1).action_suggestion_generate()
            self.assertNotification(
                action,
                "warning",
                "El modelo no respondió en 60 segundos. Inténtelo de nuevo más "
                "tarde.",
            )
            log = self.logs()[-1]
            self.assertEqual((log.status, log.error_kind), ("error", "timeout"))
            self.assertEqual(self.lead_as(self.u1).suggestion_id, first)
        with fake_language_model() as fake:
            action = self.lead_as(self.u1).action_suggestion_generate()
        self.assertEqual(fake.requests, [])
        self.assertNotification(action, "warning")
        self.assertIn(
            "El proveedor Prueba falló varias veces seguidas",
            action["params"]["message"],
        )
        self.assertEqual(self.suggestions(), first)

    def test_58_budget(self):
        """R52 (test 58): the company's monthly limit."""
        self.c1.language_model_monthly_requests = 1
        self.make_log(self.env.cr.now())
        with fake_language_model() as fake:
            action = self.lead_as(self.u1).action_suggestion_generate()
        self.assertNotification(
            action,
            "warning",
            "Se alcanzó el límite mensual de solicitudes de Comercial Ejemplo SRL.",
        )
        self.assertEqual(fake.requests, [])
        self.assertFalse(self.suggestions())

    # -- using the suggestion (R151 to R154) -------------------------------------

    def test_151_edit_in_place(self):
        """R150, R151: the texts are edited on the lead form; the input hash
        does not change."""
        self.generate()
        suggestion = self.suggestions()
        input_hash = suggestion.input_hash
        lead = self.lead_as(self.u1)
        lead.suggestion_reply = "Hola Carla, la llamo el lunes."
        self.assertEqual(suggestion.reply, "Hola Carla, la llamo el lunes.")
        self.assertEqual(suggestion.input_hash, input_hash)
        lead.invalidate_recordset()
        self.assertFalse(lead.suggestion_stale)
        # Without the group, the texts cannot be changed.
        self.o1.user_id = False
        with self.assertRaises(AccessError):
            self.lead_as(self.u3).suggestion_reply = "Otro texto"
        self.assertEqual(suggestion.reply, "Hola Carla, la llamo el lunes.")

    def test_65_use_reply_with_notice(self):
        """R152, R125 (test 65): the composer's body is escaped text, with the
        notice in the reply's language."""
        self.generate(
            answer=json.dumps(
                dict(ANSWER1_DATA, reply=PAY_REPLY)
            )
        )
        self.as_admin(self.c1).write({"lead_suggestion_disclosure": "footer"})
        suggestion = self.suggestions()
        action = self.lead_as(self.u1).action_suggestion_use_reply()
        self.assertEqual(action["res_model"], "mail.compose.message")
        self.assertEqual(action["target"], "new")
        context = action["context"]
        self.assertEqual(
            context["default_body"],
            PAY_HTML
            + "<p>Este mensaje se preparó con ayuda de un sistema automático y lo "
            "revisó una persona antes de enviarlo.</p>",
        )
        self.assertEqual(context["default_model"], "crm.lead")
        self.assertEqual(context["default_res_ids"], [self.o1.id])
        self.assertEqual(context["default_composition_mode"], "comment")
        self.assertEqual(context["default_subtype_xmlid"], "mail.mt_comment")
        self.assertIs(context["default_template_id"], False)
        self.assertEqual(context["default_partner_ids"], [self.p1.id])
        self.assertTrue(suggestion.reply_used)
        suggestion.sudo().reply_lang = "en"
        body = self.lead_as(self.u1).action_suggestion_use_reply()["context"][
            "default_body"
        ]
        self.assertTrue(
            body.endswith(
                "<p>This message was prepared with the help of an automated system "
                "and reviewed by a person before sending.</p>"
            )
        )
        self.as_admin(self.c1).write({"lead_suggestion_disclosure": "none"})
        body = self.lead_as(self.u1).action_suggestion_use_reply()["context"][
            "default_body"
        ]
        self.assertEqual(
            body,
            PAY_HTML,
        )

    def test_152_line_breaks(self):
        """R152: line breaks become <br/>, the whole in one paragraph."""
        self.generate()
        self.suggestions().sudo().reply = "Hola\nlínea 2\n\nlínea 4"
        body = self.lead_as(self.u1).action_suggestion_use_reply()["context"][
            "default_body"
        ]
        self.assertEqual(body, "<p>Hola<br/>línea 2<br/><br/>línea 4</p>")

    def test_67_create_activity(self):
        """R153 (test 67): an activity form with the next step; nothing is
        created until the user saves it."""
        self.generate()
        suggestion = self.suggestions()
        activities = self.env["mail.activity"].search_count([])
        action = self.lead_as(self.u1).action_suggestion_create_activity()
        self.assertEqual(action["res_model"], "mail.activity")
        self.assertEqual(action["target"], "new")
        context = action["context"]
        self.assertEqual(
            context["default_activity_type_id"],
            self.env.ref("mail.mail_activity_data_todo").id,
        )
        self.assertEqual(
            context["default_summary"],
            "Llamar a Carla Ficticia el lunes para revisar la propuesta.",
        )
        self.assertEqual(context["default_user_id"], self.u1.id)
        self.assertEqual(context["default_res_id"], self.o1.id)
        self.assertEqual(
            context["default_res_model_id"],
            self.env["ir.model"]._get_id("crm.lead"),
        )
        self.assertEqual(
            context["default_note"],
            "<p>Llamar a Carla Ficticia el lunes para revisar la propuesta.</p>",
        )
        self.assertEqual(self.env["mail.activity"].search_count([]), activities)
        self.assertTrue(suggestion.activity_created)
        # Saving the form creates it, on the lead.
        activity = (
            self.env["mail.activity"]
            .with_user(self.u1)
            .with_context(**context)
            .create({})
        )
        self.assertEqual(activity.res_model, "crm.lead")
        self.assertEqual(activity.res_id, self.o1.id)

    def test_153_long_next_step(self):
        """R153: the summary is the first line of the next step, at most 80
        characters."""
        self.generate()
        self.suggestions().sudo().next_step = "x" * 100 + "\nSegunda línea"
        action = self.lead_as(self.u1).action_suggestion_create_activity()
        self.assertEqual(action["context"]["default_summary"], "x" * 80)

    def test_154_feedback(self):
        """R154: "Useful", and "Not useful" with its reason; never sent."""
        self.generate()
        suggestion = self.suggestions()
        lead = self.lead_as(self.u1)
        with fake_language_model() as fake:
            action = lead.action_suggestion_not_useful()
            wizard = (
                self.env[action["res_model"]]
                .with_user(self.u1)
                .with_context(**action["context"])
                .create({"reason": "tone", "note": "Muy formal"})
            )
            wizard.action_save()
            self.assertEqual(suggestion.feedback, "not_useful")
            self.assertEqual(suggestion.feedback_reason, "tone")
            self.assertEqual(suggestion.feedback_note, "Muy formal")
            self.assertEqual(suggestion.feedback_user_id, self.u1)
            self.assertTrue(suggestion.feedback_date)
            lead.action_suggestion_useful()
            self.assertEqual(suggestion.feedback, "useful")
            self.assertFalse(suggestion.feedback_reason)
        self.assertEqual(fake.requests, [])

    # -- access (R155) ------------------------------------------------------------

    def test_71_access(self):
        """R155 (test 71): suggestions follow the access to their lead."""
        self.generate()
        suggestion = self.suggestions()
        with self.assertRaises(AccessError):
            suggestion.with_user(self.u2).with_context(
                allowed_company_ids=self.c1.ids
            ).read(["next_step"])
        manager = self._make_user(
            "Gerente Ventas",
            "gerente.ventas",
            "es_ES",
            groups="sales_team.group_sale_manager",
        )
        values = suggestion.with_user(manager).with_context(
            allowed_company_ids=self.c1.ids
        ).read(["next_step"])
        self.assertEqual(values[0]["next_step"], ANSWER1_STORED["next_step"])
        # Nobody writes or creates suggestions directly.
        with self.assertRaises(AccessError):
            suggestion.with_user(self.u1).write({"input_hash": "x"})
        with self.assertRaises(AccessError):
            self.env["crm.lead.suggestion"].with_user(self.u1).create(
                {"lead_id": self.o1.id, "company_id": self.c1.id}
            )

    # -- retention (R124) ---------------------------------------------------------

    def test_72_retention(self):
        """R124 (test 72): suggestions older than the retention are deleted."""
        Suggestion = self.env["crm.lead.suggestion"].sudo()
        old = Suggestion.create(
            {
                "lead_id": self.o1.id,
                "company_id": self.c1.id,
                "date": "2026-07-03 08:00:00",
                "feedback": "not_useful",
                "feedback_reason": "wrong",
            }
        )
        kept = Suggestion.create(
            {
                "lead_id": self.o1.id,
                "company_id": self.c1.id,
                "date": "2026-07-05 08:00:00",
            }
        )
        with freeze_time("2026-12-31 08:00:00"):
            Suggestion._gc_lead_suggestions()
        self.assertFalse(old.exists())
        self.assertTrue(kept.exists())
