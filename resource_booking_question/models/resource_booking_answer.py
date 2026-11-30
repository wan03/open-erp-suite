# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError

from .resource_booking_question import ANSWER_TYPES, OPTION_TYPES


class ResourceBookingAnswer(models.Model):
    """One answer of a booking (R19).

    The label, kind, text and sequence are copied when the answer is given, so
    that renaming or deleting the question or its options later does not change
    what was answered (R23).
    """

    _name = "resource.booking.answer"
    _description = "Answer given when booking"
    _order = "sequence, id"
    _rec_name = "question_label"

    _unique_question_per_booking = models.Constraint(
        "UNIQUE(booking_id, question_id)",
        "A booking can have only one answer per question.",
    )

    booking_id = fields.Many2one(
        comodel_name="resource.booking",
        string="Booking",
        required=True,
        index=True,
        ondelete="cascade",
    )
    question_id = fields.Many2one(
        comodel_name="resource.booking.question",
        string="Question",
        index=True,
        ondelete="set null",
    )
    question_label = fields.Char(
        string="Label", help="The question as it was shown when answering."
    )
    answer_type = fields.Selection(selection=ANSWER_TYPES, string="Answer kind")
    value_text = fields.Text(string="Answer")
    option_ids = fields.Many2many(
        comodel_name="resource.booking.question.option",
        string="Chosen options",
    )
    sequence = fields.Integer(
        default=10, help="The question's sequence when it was answered."
    )

    @api.constrains("question_id", "option_ids")
    def _check_options_of_question(self):
        """R20: chosen options belong to the answer's question."""
        for answer in self.filtered("question_id"):
            question = answer.question_id.with_context(active_test=False)
            if answer.option_ids - question.option_ids:
                raise ValidationError(
                    self.env._(
                        "The options chosen must belong to the question “%(question)s”.",
                        question=answer.question_id.name,
                    )
                )

    @api.onchange("question_id")
    def _onchange_question_id(self):
        for answer in self.filtered("question_id"):
            answer.update(answer._question_values(answer.question_id))

    @api.onchange("option_ids")
    def _onchange_option_ids(self):
        for answer in self:
            if answer.answer_type in OPTION_TYPES:
                answer.value_text = answer._options_text(answer.option_ids)

    @api.model
    def _question_values(self, question):
        return {
            "question_label": question.name,
            "answer_type": question.answer_type,
            "sequence": question.sequence,
        }

    @api.model
    def _options_text(self, options):
        """R19: option names joined by ", ", in option order."""
        return ", ".join(options.sorted(lambda o: (o.sequence, o.id)).mapped("name"))

    @api.model_create_multi
    def create(self, vals_list):
        Question = self.env["resource.booking.question"]
        Option = self.env["resource.booking.question.option"]
        for vals in vals_list:
            question = Question.browse(vals.get("question_id"))
            for key, value in self._question_values(question).items():
                if question and not vals.get(key):
                    vals[key] = value
            if "value_text" not in vals and vals.get("option_ids"):
                options = self._options_from_commands(Option, vals["option_ids"])
                vals["value_text"] = self._options_text(options)
        answers = super().create(vals_list)
        answers.booking_id._sync_answers_to_meeting()
        return answers

    def write(self, vals):
        bookings = self.booking_id
        result = super().write(vals)
        if "option_ids" in vals and "value_text" not in vals:
            for answer in self.filtered(lambda a: a.answer_type in OPTION_TYPES):
                super(ResourceBookingAnswer, answer).write(
                    {"value_text": self._options_text(answer.option_ids)}
                )
        (bookings | self.booking_id)._sync_answers_to_meeting()
        return result

    def unlink(self):
        bookings = self.booking_id
        result = super().unlink()
        bookings.exists()._sync_answers_to_meeting()
        return result

    @api.model
    def _options_from_commands(self, Option, commands):
        """Options named by x2many commands (set, link) or a list of ids."""
        ids = []
        for command in commands:
            if isinstance(command, int):
                ids.append(command)
            elif command[0] == Command.SET:
                ids = list(command[2])
            elif command[0] == Command.LINK:
                ids.append(command[1])
        return Option.browse(ids)
