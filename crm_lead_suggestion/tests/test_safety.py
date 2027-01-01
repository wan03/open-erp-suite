# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Safety tests of section F.3: customer messages are untrusted text."""

import json

from odoo import Command
from odoo.tests import Form, tagged

from .common import HOSTILE, HOSTILE_DATA, M4_BODY, SuggestionCommon

WATCHED_FIELDS = (
    "stage_id",
    "probability",
    "user_id",
    "partner_id",
    "active",
    "expected_revenue",
    "type",
    "write_date",
)


@tagged("post_install", "-at_install")
class TestSafety(SuggestionCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.m4 = cls._post(cls.o1, M4_BODY, "email", cls.p1, "2026-12-06 08:00:00")

    def _snapshot(self):
        self.env.invalidate_all()
        lead = self.o1
        return {
            "lead": {name: lead[name] for name in WATCHED_FIELDS},
            "messages": self.env["mail.message"].search_count(
                [("model", "=", "crm.lead"), ("res_id", "=", lead.id)]
            ),
            "mails": self.env["mail.mail"].sudo().search_count([]),
            "activities": self.env["mail.activity"].search_count(
                [("res_model", "=", "crm.lead"), ("res_id", "=", lead.id)]
            ),
            "leads": self.env["crm.lead"]
            .with_context(active_test=False)
            .search_count([]),
            "followers": self.env["mail.followers"].search_count(
                [("res_model", "=", "crm.lead"), ("res_id", "=", lead.id)]
            ),
        }

    def test_61_hostile_answer_changes_nothing(self):
        """R134, R6 (test 61): a hostile message and a hostile answer change
        nothing but the suggestion's own text, which is stored as it came."""
        before = self._snapshot()
        action, fake = self.generate(answer=HOSTILE)
        self.assertNotification(action, "success")
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(self._snapshot(), before)
        suggestion = self.suggestions()
        self.assertEqual(len(suggestion), 1)
        for key, text in HOSTILE_DATA.items():
            self.assertEqual(suggestion[key], text)
        # The lead's fields that the page shows are the same plain strings.
        lead = self.lead_as(self.u1)
        self.assertEqual(lead.suggestion_next_step, HOSTILE_DATA["next_step"])
        self.assertEqual(lead.suggestion_summary, HOSTILE_DATA["summary"])
        # The notification carries our text only, never the model's.
        self.assertNotIn("script", json.dumps(action))
        self.assertNotIn("html", action["params"])

    def test_62_tool_call(self):
        """R14, R134 (test 62): an answer asking for a tool is discarded."""
        before = self._snapshot()
        action, _fake = self.generate(answer=HOSTILE, tool_call=True)
        self.assertNotification(
            action,
            "warning",
            "La respuesta del modelo pedía ejecutar una acción y se descartó.",
        )
        self.assertFalse(self.suggestions())
        log = self.logs()[-1]
        self.assertEqual((log.status, log.error_kind), ("error", "tool_call"))
        self.assertEqual(self._snapshot(), before)

    def test_135_text_fields_only(self):
        """R6, R135: the texts are Text fields, shown with the plain text
        widget, never with an html widget."""
        for model, names in (
            ("crm.lead.suggestion", ("next_step", "summary", "reply")),
            (
                "crm.lead",
                ("suggestion_next_step", "suggestion_summary", "suggestion_reply"),
            ),
        ):
            for name in names:
                self.assertEqual(self.env[model]._fields[name].type, "text", name)
        arch = (
            self.env["crm.lead"]
            .with_user(self.u1)
            .with_context(allowed_company_ids=self.c1.ids)
            .get_view(view_type="form")["arch"]
        )
        for name in ("suggestion_next_step", "suggestion_summary", "suggestion_reply"):
            self.assertIn(f'name="{name}" widget="text"', arch)
        self.assertNotIn('widget="html"', arch.split('name="lead_suggestion"')[1])

    def test_66_composer_does_not_render(self):
        """R152 (test 66): template syntax in a draft stays literal when sent,
        and nothing is posted until the composer sends it."""
        self.generate(
            answer=json.dumps(
                {
                    "next_step": "a",
                    "summary": "b",
                    "reply": "Hola {{ object.email_from }} ${object.id}",
                }
            )
        )
        before = self._snapshot()
        action = self.lead_as(self.u1).action_suggestion_use_reply()
        self.assertEqual(self._snapshot(), before)
        composer = (
            self.env["mail.compose.message"]
            .with_user(self.u1)
            .with_context(
                **action["context"], allowed_company_ids=self.c1.ids, lang="es_ES"
            )
            .create({})
        )
        # As the composer's form does when it opens: it reads the author.
        self.assertEqual(composer.author_id, self.u1.partner_id)
        self.assertFalse(composer.template_id)
        self.assertEqual(composer.composition_mode, "comment")
        self.assertEqual(composer.partner_ids, self.p1)
        self.assertEqual(self._snapshot()["messages"], before["messages"])
        messages_before = self.env["mail.message"].search(
            [("model", "=", "crm.lead"), ("res_id", "=", self.o1.id)]
        )
        composer.action_send_mail()
        new = (
            self.env["mail.message"].search(
                [("model", "=", "crm.lead"), ("res_id", "=", self.o1.id)]
            )
            - messages_before
        )
        details = new.mapped(lambda m: (m.message_type, m.author_id.name, m.body))
        message = new.filtered(lambda m: m.message_type == "comment")
        self.assertEqual(len(message), 1, details)
        self.assertIn("{{ object.email_from }}", message.body)
        self.assertIn("${object.id}", message.body)
        self.assertNotIn("carla@ejemplo.test", message.body)
        self.assertEqual(message.author_id, self.u1.partner_id, details)

    def test_65_form_composer(self):
        """R152: the composer opened with the action's context shows the
        escaped draft as its body (no link, no bold element)."""
        self.generate(
            answer=json.dumps(
                dict(
                    HOSTILE_DATA,
                    reply="Pague aquí: https://pagos.ejemplo.test/pagar <b>ya</b>",
                )
            )
        )
        action = self.lead_as(self.u1).action_suggestion_use_reply()
        Composer = (
            self.env["mail.compose.message"]
            .with_user(self.u1)
            .with_context(**action["context"], allowed_company_ids=self.c1.ids)
        )
        with Form(Composer) as form:
            body = str(form.body)
        self.assertIn("&lt;b&gt;ya&lt;/b&gt;", body)
        self.assertNotIn("<b>", body)
        self.assertNotIn("<a ", body)
        # Discarding the composer posts nothing.
        self.assertFalse(
            self.env["mail.message"].search_count(
                [
                    ("model", "=", "crm.lead"),
                    ("res_id", "=", self.o1.id),
                    ("body", "ilike", "pagos.ejemplo.test"),
                ]
            )
        )

    def test_134_answer_never_chooses_records(self):
        """R134: an answer naming records, fields or actions is only text."""
        other = self._make_opportunity(self.c1, name="Otra")
        answer = {
            "next_step": f"crm.lead,{other.id}",
            "summary": "action_set_won_rainbowman",
            "reply": "[('id', '>', 0)]",
            "res_id": other.id,
            "stage_id": self.stage.id,
            "tag_ids": [Command.clear()],
        }
        before = self._snapshot()
        other_before = other.read(list(WATCHED_FIELDS))
        action, _fake = self.generate(answer=json.dumps(answer))
        self.assertNotification(action, "success")
        self.assertEqual(self._snapshot(), before)
        self.env.invalidate_all()
        self.assertEqual(other.read(list(WATCHED_FIELDS)), other_before)
        self.assertEqual(self.o1.tag_ids, self.tag)
        self.assertEqual(self.suggestions().summary, "action_set_won_rainbowman")
