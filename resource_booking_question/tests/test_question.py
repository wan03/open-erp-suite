# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 16, 17, 20 (types) and 66 (questions) of
specs/website_resource_booking.md, section B."""

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, freeze_time, tagged

from .common import T0, QuestionCase


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestQuestion(QuestionCase):
    def test_01_question_fields(self):
        """R17: a type has an ordered list of questions with a label, a kind, a
        required flag, a hint, a sequence and an active flag."""
        self.assertEqual(
            self.demo.question_ids.mapped("name"),
            ["Company name", "Team size", "Anything else?"],
        )
        self.assertEqual(
            self.demo.question_ids.mapped("answer_type"), ["line", "choice", "text"]
        )
        self.assertEqual(self.demo.question_ids.mapped("required"), [True, True, False])
        self.assertTrue(all(self.demo.question_ids.mapped("active")))
        # Order follows the sequence.
        self.q1.sequence = 10
        self.demo.invalidate_recordset(["question_ids"])
        self.assertEqual(self.demo.question_ids, self.q2 + self.q3 + self.q1)
        # Archived questions leave the list.
        self.q3.active = False
        self.demo.invalidate_recordset(["question_ids"])
        self.assertEqual(self.demo.question_ids, self.q2 + self.q1)
        self.q1.help_text = "As on your invoices"
        self.assertEqual(self.q1.help_text, "As on your invoices")
        kinds = dict(self.q1._fields["answer_type"].selection)
        self.assertEqual(set(kinds), {"line", "text", "choice", "choices"})

    def test_02_label_length(self):
        """R17: the label is required and at most 255 characters."""
        self.q1.name = "x" * 255
        with self.assertRaises(ValidationError):
            self.q1.name = "x" * 256
        with self.assertRaises(ValidationError):
            self.env["resource.booking.question"].create(
                {"type_id": self.demo.id, "name": "y" * 256, "answer_type": "text"}
            )

    def test_03_label_and_hint_translatable(self):
        """R17, R18: label, hint and option names are translatable."""
        Question = self.env["resource.booking.question"]
        self.assertTrue(Question._fields["name"].translate)
        self.assertTrue(Question._fields["help_text"].translate)
        Option = self.env["resource.booking.question.option"]
        self.assertTrue(Option._fields["name"].translate)

    def test_04_choice_needs_options(self):
        """R18 (test 16): saving a `choice` or `choices` question without an
        option raises ValidationError."""
        Question = self.env["resource.booking.question"]
        for kind in ("choice", "choices"):
            with self.assertRaises(ValidationError):
                Question.create(
                    {"type_id": self.demo.id, "name": "Pick", "answer_type": kind}
                )
        with self.assertRaises(ValidationError):
            self.q3.answer_type = "choices"
        with self.assertRaises(ValidationError):
            self.q2.option_ids = [Command.clear()]
        # With options it saves.
        question = Question.create(
            {
                "type_id": self.demo.id,
                "name": "Topics",
                "answer_type": "choices",
                "option_ids": [Command.create({"name": "Stock"})],
            }
        )
        self.assertEqual(question.option_ids.mapped("name"), ["Stock"])

    def test_05_line_or_text_drops_options(self):
        """R18 (test 16): changing Q2 to `line` deletes its options; `line` and
        `text` questions have no options."""
        options = self.q2.option_ids
        self.opt_51.active = False
        self.q2.answer_type = "line"
        self.assertFalse(options.exists())
        self.assertFalse(
            self.env["resource.booking.question.option"]
            .with_context(active_test=False)
            .search([("question_id", "=", self.q2.id)])
        )
        question = self.env["resource.booking.question"].create(
            {
                "type_id": self.demo.id,
                "name": "Notes",
                "answer_type": "text",
                "option_ids": [Command.create({"name": "Ignored"})],
            }
        )
        self.assertFalse(question.option_ids)

    def test_06_options_ordered(self):
        """R18: options are ordered by sequence."""
        self.assertEqual(self.q2.option_ids.mapped("name"), ["1-10", "11-50", "51+"])
        self.opt_1_10.sequence = 10
        self.q2.invalidate_recordset(["option_ids"])
        self.assertEqual(self.q2.option_ids.mapped("name"), ["11-50", "51+", "1-10"])

    def test_07_validate_answers_cleans(self):
        """R20 (test 17): values are stripped; a choice becomes a list of one
        option id; unanswered optional questions are left out."""
        values, errors = self.demo.question_ids._validate_answers(
            {self.q1.id: "  Ejemplo Muebles SRL ", self.q2.id: str(self.opt_11_50.id)}
        )
        self.assertEqual(errors, {})
        self.assertEqual(
            values, {self.q1.id: "Ejemplo Muebles SRL", self.q2.id: [self.opt_11_50.id]}
        )

    def test_08_validate_answers_required(self):
        """R20 (test 17): a required question needs a non-blank value."""
        values, errors = self.demo.question_ids._validate_answers(
            {self.q2.id: str(self.opt_11_50.id)}
        )
        self.assertEqual(set(errors), {self.q1.id})
        self.assertEqual(values, {})
        _values, errors = self.demo.question_ids._validate_answers(
            {self.q1.id: "   ", self.q2.id: ""}
        )
        self.assertEqual(set(errors), {self.q1.id, self.q2.id})

    def test_09_validate_answers_line(self):
        """R20 (test 17): a `line` answer is at most 255 characters, with no line
        break."""
        questions = self.demo.question_ids
        q2 = {self.q2.id: str(self.opt_11_50.id)}
        _values, errors = questions._validate_answers({self.q1.id: "a" * 256, **q2})
        self.assertEqual(set(errors), {self.q1.id})
        values, errors = questions._validate_answers(
            {self.q1.id: " " + "a" * 255 + " ", **q2}
        )
        self.assertEqual(errors, {})
        self.assertEqual(values[self.q1.id], "a" * 255)
        for value in ("line1\nline2", "line1\rline2"):
            _values, errors = questions._validate_answers({self.q1.id: value, **q2})
            self.assertEqual(set(errors), {self.q1.id})

    def test_10_validate_answers_text(self):
        """R20 (test 17): a `text` answer is at most 5,000 characters and may
        have line breaks."""
        questions = self.demo.question_ids
        base = {self.q1.id: "x", self.q2.id: str(self.opt_11_50.id)}
        _values, errors = questions._validate_answers({**base, self.q3.id: "b" * 5001})
        self.assertEqual(set(errors), {self.q3.id})
        values, errors = questions._validate_answers(
            {**base, self.q3.id: "one\ntwo " + "b" * 4992}
        )
        self.assertEqual(errors, {})
        self.assertEqual(values[self.q3.id], "one\ntwo " + "b" * 4992)

    def test_11_validate_answers_options(self):
        """R20 (test 17): options must belong to that question and be active; a
        `choice` takes exactly one."""
        other = self.env["resource.booking.question"].create(
            {
                "type_id": self.demo.id,
                "name": "Preferred language",
                "answer_type": "choices",
                "option_ids": [
                    Command.create({"name": "Spanish"}),
                    Command.create({"name": "English"}),
                ],
            }
        )
        questions = self.demo.question_ids - other
        _values, errors = questions._validate_answers(
            {self.q1.id: "x", self.q2.id: str(other.option_ids[0].id)}
        )
        self.assertEqual(set(errors), {self.q2.id})
        _values, errors = questions._validate_answers(
            {self.q1.id: "x", self.q2.id: [self.opt_1_10.id, self.opt_51.id]}
        )
        self.assertEqual(set(errors), {self.q2.id})
        _values, errors = questions._validate_answers(
            {self.q1.id: "x", self.q2.id: "not a number"}
        )
        self.assertEqual(set(errors), {self.q2.id})
        self.opt_51.active = False
        _values, errors = questions._validate_answers(
            {self.q1.id: "x", self.q2.id: self.opt_51.id}
        )
        self.assertEqual(set(errors), {self.q2.id})

    def test_12_validate_answers_choices(self):
        """R20: a `choices` answer is a list of option ids; a required one needs
        at least one; unknown question ids are ignored."""
        question = self.env["resource.booking.question"].create(
            {
                "type_id": self.demo.id,
                "name": "Modules of interest",
                "answer_type": "choices",
                "required": True,
                "option_ids": [
                    Command.create({"sequence": 1, "name": "Sales"}),
                    Command.create({"sequence": 2, "name": "Stock"}),
                    Command.create({"sequence": 3, "name": "Accounting"}),
                ],
            }
        )
        sales, stock, accounting = question.option_ids
        questions = self.demo.question_ids
        base = {self.q1.id: "x", self.q2.id: self.opt_11_50.id, -1: "ignored"}
        values, errors = questions._validate_answers(
            {**base, question.id: [str(accounting.id), str(sales.id)]}
        )
        self.assertEqual(errors, {})
        self.assertEqual(values[question.id], [sales.id, accounting.id])
        self.assertNotIn(-1, values)
        _values, errors = questions._validate_answers({**base, question.id: []})
        self.assertEqual(set(errors), {question.id})
        _values, errors = questions._validate_answers(base)
        self.assertEqual(set(errors), {question.id})
        question.required = False
        values, errors = questions._validate_answers({**base, question.id: []})
        self.assertEqual(errors, {})
        self.assertNotIn(question.id, values)
        values, errors = questions._validate_answers({**base, question.id: stock.id})
        self.assertEqual(values[question.id], [stock.id])

    def test_13_copy_type(self):
        """R24 (test 20): duplicating a type duplicates its questions and
        options."""
        copy = self.demo.copy()
        self.assertEqual(len(copy.question_ids), 3)
        self.assertFalse(copy.question_ids & self.demo.question_ids)
        self.assertEqual(
            copy.question_ids.mapped("name"),
            ["Company name", "Team size", "Anything else?"],
        )
        self.assertEqual(len(copy.question_ids[1].option_ids), 3)
        self.assertEqual(
            copy.question_ids[1].option_ids.mapped("name"), ["1-10", "11-50", "51+"]
        )
        self.assertFalse(copy.question_ids[1].option_ids & self.q2.option_ids)
        self.assertEqual(len(self.demo.question_ids), 3)

    def test_14_type_form(self):
        """R85 (test 66): a manager adds a `choice` question with two options
        from the type form's Questions tab."""
        form = Form(self.demo.with_user(self.marta))
        with form.question_ids.new() as question:
            question.name = "Preferred channel"
            question.answer_type = "choice"
            question.help_text = "How we should reach you"
            with question.option_ids.new() as option:
                option.name = "Phone"
            with question.option_ids.new() as option:
                option.name = "Email"
        form.save()
        new = self.demo.question_ids.filtered(lambda q: q.name == "Preferred channel")
        self.assertEqual(new.answer_type, "choice")
        self.assertEqual(new.option_ids.mapped("name"), ["Phone", "Email"])
        arch = self.env["resource.booking.type"].get_view(view_type="form")["arch"]
        self.assertIn('name="question_ids"', arch)
