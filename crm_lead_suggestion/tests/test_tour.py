# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json

from odoo.tests import HttpCase, tagged

from odoo.addons.language_model_provider.tests.common import fake_language_model

from .common import ANSWER1, ANSWER1_TOKENS, HOSTILE, HOSTILE_DATA, SuggestionCommon


@tagged("post_install", "-at_install")
class TestTours(SuggestionCommon, HttpCase):
    def _url(self, lead=None):
        return f"/odoo/crm.lead/{(lead or self.o1).id}"

    def _messages(self):
        return self.env["mail.message"].search(
            [("model", "=", "crm.lead"), ("res_id", "=", self.o1.id)]
        )

    def test_63_tour_markup_is_text(self):
        """R135, R151 (test 63, tour): the hostile answer is shown as text; no
        script, image or link is made from it."""
        self.generate(answer=HOSTILE)
        self.start_tour(
            self._url(), "crm_lead_suggestion_safety_tour", login=self.u1.login
        )

    def test_64_tour_reply_needs_send(self):
        """R152 (test 64, tour): the composer shows the draft as text; discarding
        posts nothing; only "Send" posts, once, as U1, with the text escaped."""
        self.generate(answer=HOSTILE)
        before = self._messages()
        self.start_tour(
            self._url(), "crm_lead_suggestion_reply_tour", login=self.u1.login
        )
        new = self._messages() - before
        self.assertEqual(len(new), 1)
        self.assertEqual(new.message_type, "comment")
        self.assertEqual(new.author_id, self.u1.partner_id)
        self.assertIn("&lt;b&gt;ya&lt;/b&gt;", new.body)
        self.assertNotIn("<b>", new.body)
        self.assertNotIn("<a ", new.body)
        self.assertTrue(self.suggestions().reply_used)
        self.assertEqual(self.suggestions().reply, HOSTILE_DATA["reply"])

    def test_68_tour_edit_then_use(self):
        """R151 (test 68, tour): generate, edit the draft, save and use it; the
        input hash does not change."""
        with fake_language_model() as fake:
            fake.answer(ANSWER1, **ANSWER1_TOKENS)
            self.start_tour(
                self._url(), "crm_lead_suggestion_edit_tour", login=self.u1.login
            )
        self.assertEqual(len(fake.requests), 1)
        suggestion = self.suggestions()
        self.assertEqual(len(suggestion), 1)
        self.assertEqual(suggestion.reply, "Hola Carla, la llamo el lunes.")
        self.assertEqual(suggestion.input_hash, suggestion.request_log_id.request_hash)
        self.assertEqual(
            suggestion.input_hash, self.build()["input_hash"], "hash changed"
        )

    def test_69_tour_feedback(self):
        """R154 (test 69, tour): "Not useful" with a reason and a note, then
        "Useful"; nothing reaches the model."""
        self.generate()
        suggestion = self.suggestions()
        with fake_language_model() as fake:
            self.start_tour(
                self._url(),
                "crm_lead_suggestion_not_useful_tour",
                login=self.u1.login,
            )
            self.assertEqual(suggestion.feedback, "not_useful")
            self.assertEqual(suggestion.feedback_reason, "tone")
            self.assertEqual(suggestion.feedback_note, "Muy formal")
            self.assertEqual(suggestion.feedback_user_id, self.u1)
            self.start_tour(
                self._url(), "crm_lead_suggestion_useful_tour", login=self.u1.login
            )
            self.assertEqual(suggestion.feedback, "useful")
            self.assertEqual(suggestion.feedback_user_id, self.u1)
        self.assertEqual(fake.requests, [])
        self.assertEqual(len(self.logs()), 1)

    def test_70_tour_labels(self):
        """R156 (test 70, tour): the page in Spanish for U1 and in English for
        U2."""
        self.generate()
        self.start_tour(
            self._url(), "crm_lead_suggestion_labels_es_tour", login=self.u1.login
        )
        o3 = self._make_opportunity(self.c1, user_id=self.u2.id, name="Otra")
        self.generate(
            user=self.u2,
            lead=o3,
            answer=json.dumps({"next_step": "a", "summary": "b", "reply": "c"}),
        )
        self.start_tour(
            self._url(o3), "crm_lead_suggestion_labels_en_tour", login=self.u2.login
        )
