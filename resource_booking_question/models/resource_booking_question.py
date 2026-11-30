# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

ANSWER_TYPES = [
    ("line", "One line of text"),
    ("text", "Several lines of text"),
    ("choice", "One option"),
    ("choices", "Any number of options"),
]
# Kinds answered by picking options (R18).
OPTION_TYPES = ("choice", "choices")
# Limits of R17 and R20 (spec Q9).
LABEL_MAX = 255
LINE_MAX = 255
TEXT_MAX = 5000


class ResourceBookingQuestion(models.Model):
    _name = "resource.booking.question"
    _description = "Question asked when booking"
    _order = "sequence, id"

    type_id = fields.Many2one(
        comodel_name="resource.booking.type",
        string="Booking type",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(
        string="Label",
        required=True,
        translate=True,
        help="Up to 255 characters.",
    )
    answer_type = fields.Selection(
        selection=ANSWER_TYPES, string="Answer kind", required=True, default="line"
    )
    required = fields.Boolean(
        help="On the booking page, the booking cannot be sent without an answer. "
        "Staff may still leave it empty in the back office."
    )
    help_text = fields.Text(
        string="Hint", translate=True, help="Shown under the field when booking."
    )
    option_ids = fields.One2many(
        comodel_name="resource.booking.question.option",
        inverse_name="question_id",
        string="Options",
        copy=True,
    )
    active = fields.Boolean(default=True)

    @api.constrains("name")
    def _check_name_length(self):
        """R17: labels are at most 255 characters."""
        for question in self:
            if len(question.name or "") > LABEL_MAX:
                raise ValidationError(
                    self.env._(
                        "The label of a question can have at most %(max)s "
                        "characters.",
                        max=LABEL_MAX,
                    )
                )

    @api.constrains("answer_type", "option_ids")
    def _check_options(self):
        """R18: a question answered with options needs at least one."""
        for question in self:
            if question.answer_type in OPTION_TYPES and not question.option_ids:
                raise ValidationError(
                    self.env._(
                        "The question “%(question)s” needs at least one option.",
                        question=question.name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        questions = super().create(vals_list)
        questions._drop_text_options()
        return questions

    def write(self, vals):
        result = super().write(vals)
        if "answer_type" in vals or "option_ids" in vals:
            self._drop_text_options()
        return result

    def _drop_text_options(self):
        """R18: `line` and `text` questions have no options."""
        text_questions = self.filtered(lambda q: q.answer_type not in OPTION_TYPES)
        options = (
            self.env["resource.booking.question.option"]
            .with_context(active_test=False)
            .search([("question_id", "in", text_questions.ids)])
        )
        options.unlink()

    def _validate_answers(self, raw):
        """Check and clean the answers submitted for these questions (R20).

        ``self`` holds the questions asked, usually the active questions of one
        booking type. ``raw`` maps a question id (int, or digits as a string) to
        the submitted value: a string for `line` and `text`; an option id, or a
        list of option ids, for `choice` and `choices`. Ids of other questions
        are ignored.

        Returns a pair ``(values, errors)``. When every answer is valid,
        ``errors`` is empty and ``values`` maps each answered question id to its
        cleaned value: the stripped text, or the list of chosen option ids in
        option order. Unanswered optional questions are left out. Otherwise
        ``values`` is empty and ``errors`` maps each question id in error to a
        message.
        """
        submitted = {}
        for key, value in (raw or {}).items():
            try:
                submitted[int(key)] = value
            except (TypeError, ValueError):
                continue
        values, errors = {}, {}
        for question in self:
            value = submitted.get(question.id)
            if question.answer_type in OPTION_TYPES:
                cleaned, error = question._clean_options_answer(value)
            else:
                cleaned, error = question._clean_text_answer(value)
            if not error and not cleaned and question.required:
                error = self.env._("This question needs an answer.")
            if error:
                errors[question.id] = error
            elif cleaned:
                values[question.id] = cleaned
        if errors:
            return {}, errors
        return values, {}

    def _clean_text_answer(self, value):
        """Return ``(text, error)`` for a `line` or `text` answer."""
        self.ensure_one()
        if value is None or value is False:
            value = ""
        if not isinstance(value, str):
            return "", self.env._("This answer is not valid.")
        value = value.strip()
        if self.answer_type == "line":
            if "\n" in value or "\r" in value:
                return "", self.env._("Please answer on a single line.")
            if len(value) > LINE_MAX:
                return "", self.env._(
                    "Please answer in at most %(max)s characters.", max=LINE_MAX
                )
        elif len(value) > TEXT_MAX:
            return "", self.env._(
                "Please answer in at most %(max)s characters.", max=TEXT_MAX
            )
        return value, False

    def _clean_options_answer(self, value):
        """Return ``(option ids in option order, error)`` for a `choice` or
        `choices` answer."""
        self.ensure_one()
        if value is None or value is False:
            value = []
        elif not isinstance(value, list | tuple):
            value = [value]
        ids = set()
        for item in value:
            if isinstance(item, str):
                item = item.strip()
                if not item:
                    continue
            if isinstance(item, bool):
                return [], self.env._("This answer is not valid.")
            try:
                ids.add(int(item))
            except (TypeError, ValueError):
                return [], self.env._("This answer is not valid.")
        # option_ids holds the active options only, in option order.
        allowed = self.option_ids
        if ids - set(allowed.ids):
            return [], self.env._("Please choose among the options offered.")
        if self.answer_type == "choice" and len(ids) > 1:
            return [], self.env._("Please choose only one option.")
        return [option.id for option in allowed if option.id in ids], False
