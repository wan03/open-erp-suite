# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 18-21 and 66 (answers) of specs/website_resource_booking.md,
section B."""

import psycopg2

from odoo import Command
from odoo.tests import Form, freeze_time, tagged
from odoo.tools import html2plaintext, mute_logger

from .common import T0, QuestionCase, local


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestAnswer(QuestionCase):
    def _description_lines(self, booking):
        text = html2plaintext(booking.meeting_id.description or "")
        return [line.strip() for line in text.splitlines() if line.strip()]

    def test_01_answers_stored(self):
        """R19 (test 18): a booking with answers to Q1 and Q2 stores two answers
        with the label as shown and the value as text."""
        booking = self._book_with_answers()
        answers = booking.answer_ids
        self.assertEqual(len(answers), 2)
        self.assertEqual(
            answers.mapped("question_label"), ["Company name", "Team size"]
        )
        self.assertEqual(answers.mapped("value_text"), ["Ejemplo Muebles SRL", "11-50"])
        self.assertEqual(answers.mapped("question_id"), self.q1 + self.q2)
        self.assertEqual(answers.mapped("answer_type"), ["line", "choice"])
        self.assertEqual(answers.mapped("sequence"), [1, 2])
        self.assertEqual(answers[1].option_ids, self.opt_11_50)
        self.assertFalse(answers[0].option_ids)
        # Q3, optional and unanswered, has no answer record.
        self.assertNotIn(self.q3, answers.mapped("question_id"))

    def test_02_choices_value_in_option_order(self):
        """R19: the value of a `choices` answer is the chosen option names
        joined by ", " in option order."""
        question = self.env["resource.booking.question"].create(
            {
                "type_id": self.demo.id,
                "sequence": 4,
                "name": "Modules of interest",
                "answer_type": "choices",
                "option_ids": [
                    Command.create({"sequence": 1, "name": "Sales"}),
                    Command.create({"sequence": 2, "name": "Stock"}),
                    Command.create({"sequence": 3, "name": "Accounting"}),
                ],
            }
        )
        sales, _stock, accounting = question.option_ids
        booking = self._book()
        booking._set_answers({question.id: [accounting.id, sales.id]})
        self.assertEqual(booking.answer_ids.value_text, "Sales, Accounting")
        # Staff choosing options in the backend get the same text.
        answer = self.env["resource.booking.answer"].create(
            {
                "booking_id": self._book(start=local(2027, 3, 10, 11)).id,
                "question_id": question.id,
                "option_ids": [Command.set((accounting + sales).ids)],
            }
        )
        self.assertEqual(answer.value_text, "Sales, Accounting")
        self.assertEqual(answer.question_label, "Modules of interest")
        self.assertEqual(answer.answer_type, "choices")
        self.assertEqual(answer.sequence, 4)
        answer.option_ids = [Command.set(accounting.ids)]
        self.assertEqual(answer.value_text, "Accounting")

    def test_03_one_answer_per_question(self):
        """R19: one answer per question per booking."""
        booking = self._book_with_answers()
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(psycopg2.errors.UniqueViolation),
            self.env.cr.savepoint(),
        ):
            self.env["resource.booking.answer"].create(
                {"booking_id": booking.id, "question_id": self.q1.id, "value_text": "x"}
            )
            self.env.flush_all()
        # Writing the answers again replaces them.
        booking._set_answers({self.q1.id: "Muebles del Caribe SRL"})
        self.assertEqual(
            booking.answer_ids.mapped("value_text"), ["Muebles del Caribe SRL", "11-50"]
        )

    def test_04_answers_in_meeting(self):
        """R22 (test 18): the meeting description ends with "label: value" for
        each answer, in sequence order."""
        booking = self._book_with_answers()
        self.assertTrue(booking.meeting_id)
        self.assertEqual(
            self._description_lines(booking)[-2:],
            ["Company name: Ejemplo Muebles SRL", "Team size: 11-50"],
        )
        # Sequence order is the question's sequence when answered.
        booking.answer_ids[0].sequence = 5
        self.assertEqual(
            self._description_lines(booking)[-2:],
            ["Team size: 11-50", "Company name: Ejemplo Muebles SRL"],
        )

    def test_05_answers_escaped(self):
        """R22 (test 18), R84: answers are escaped, not read as HTML."""
        booking = self._book()
        booking._set_answers(
            {self.q1.id: "<b>x</b>", self.q3.id: "<img src=x onerror=alert(1)>"}
        )
        description = str(booking.meeting_id.description)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", description)
        self.assertNotIn("<b>x</b>", description)
        self.assertIn("&lt;img", description)
        self.assertNotIn("<img", description)
        self.assertEqual(
            self._description_lines(booking)[-1],
            "Anything else?: <img src=x onerror=alert(1)>",
        )

    def test_06_answers_after_requester_advice(self):
        """R22: the block comes after the type's requester advice."""
        self.demo.requester_advice = "Bring your latest price list."
        booking = self._book_with_answers()
        lines = self._description_lines(booking)
        self.assertIn("Bring your latest price list.", lines)
        self.assertLess(
            lines.index("Bring your latest price list."),
            lines.index("Company name: Ejemplo Muebles SRL"),
        )
        self.assertEqual(lines[-1], "Team size: 11-50")
        # A later write on the booking keeps the block at the end.
        booking.write({"location": "Main office"})
        lines = self._description_lines(booking)
        self.assertEqual(lines[-1], "Team size: 11-50")
        self.assertIn("Bring your latest price list.", lines)

    def test_07_block_rewritten(self):
        """R22: the block is rewritten when answers change or the meeting is
        recreated, and only once in the description."""
        booking = self._book_with_answers()
        booking.answer_ids[0].value_text = "Muebles del Caribe SRL"
        lines = self._description_lines(booking)
        self.assertEqual(lines[-2], "Company name: Muebles del Caribe SRL")
        self.assertNotIn("Company name: Ejemplo Muebles SRL", lines)
        booking.answer_ids[1].unlink()
        lines = self._description_lines(booking)
        self.assertEqual(lines[-1], "Company name: Muebles del Caribe SRL")
        self.assertNotIn("Team size: 11-50", lines)
        booking.answer_ids.unlink()
        self.assertNotIn(
            "Company name: Muebles del Caribe SRL", self._description_lines(booking)
        )
        self.assertNotIn(
            "o_resource_booking_answers", str(booking.meeting_id.description or "")
        )
        booking._set_answers({self.q1.id: "Ejemplo Muebles SRL"})
        # Unschedule, then schedule again: the new meeting has the block.
        booking.action_unschedule()
        self.assertFalse(booking.meeting_id)
        booking.start = local(2027, 3, 11, 10)
        self.assertTrue(booking.meeting_id)
        lines = self._description_lines(booking)
        self.assertEqual(lines[-1], "Company name: Ejemplo Muebles SRL")
        self.assertEqual(lines.count("Company name: Ejemplo Muebles SRL"), 1)

    def test_08_answers_without_meeting(self):
        """R19: a pending booking (no meeting) keeps answers too."""
        booking = self.env["resource.booking"].create(
            {"type_id": self.demo.id, "partner_ids": [Command.set(self.maria.ids)]}
        )
        booking._set_answers({self.q1.id: "Ejemplo Muebles SRL"})
        self.assertEqual(booking.answer_ids.value_text, "Ejemplo Muebles SRL")
        self.assertFalse(booking.meeting_id)

    def test_09_history_kept(self):
        """R23 (test 19): renaming Q1 and deleting option "11-50" leave the
        answers unchanged."""
        booking = self._book_with_answers()
        self.q1.name = "Organisation"
        self.opt_11_50.unlink()
        booking.invalidate_recordset()
        self.assertEqual(
            booking.answer_ids.mapped("question_label"), ["Company name", "Team size"]
        )
        self.assertEqual(
            booking.answer_ids.mapped("value_text"), ["Ejemplo Muebles SRL", "11-50"]
        )
        # Deleting a whole question keeps its answer, unlinked.
        self.q1.unlink()
        booking.invalidate_recordset()
        self.assertEqual(len(booking.answer_ids), 2)
        self.assertFalse(booking.answer_ids[0].question_id)
        self.assertEqual(booking.answer_ids[0].question_label, "Company name")
        self.assertEqual(booking.answer_ids[0].value_text, "Ejemplo Muebles SRL")

    def test_10_copy_booking(self):
        """R24 (test 20): duplicating a booking does not copy its answers."""
        booking = self._book_with_answers()
        copy = booking.copy()
        self.assertFalse(copy.answer_ids)
        self.assertEqual(len(booking.answer_ids), 2)

    def test_11_backend_edit(self):
        """R21 (test 21): Ana, booked through C-Ana, edits an answer from the
        booking form; the backend does not enforce "required"."""
        booking = self._book_with_answers()
        self.assertEqual(booking.combination_id, self.c_ana)
        form = Form(booking.with_user(self.ana))
        with form.answer_ids.edit(0) as answer:
            answer.value_text = "Ejemplo Mobiliario SRL"
        form.save()
        self.assertEqual(booking.answer_ids[0].value_text, "Ejemplo Mobiliario SRL")
        self.assertEqual(
            self._description_lines(booking)[-2], "Company name: Ejemplo Mobiliario SRL"
        )
        # Deleting a required question's answer is allowed in the backend.
        form = Form(booking.with_user(self.ana))
        form.answer_ids.remove(0)
        form.save()
        self.assertEqual(booking.answer_ids.mapped("question_label"), ["Team size"])
        # Adding one back.
        form = Form(booking.with_user(self.ana))
        with form.answer_ids.new() as answer:
            answer.question_id = self.q3
            answer.value_text = "Call before coming"
        form.save()
        new = booking.answer_ids.filtered(lambda a: a.question_id == self.q3)
        self.assertEqual(new.question_label, "Anything else?")
        self.assertEqual(new.value_text, "Call before coming")

    def test_12_booking_form(self):
        """R21, R86 (test 66): the booking form has an Answers tab."""
        arch = self.env["resource.booking"].get_view(view_type="form")["arch"]
        self.assertIn('name="answer_ids"', arch)
        self.assertIn('name="answers"', arch)
