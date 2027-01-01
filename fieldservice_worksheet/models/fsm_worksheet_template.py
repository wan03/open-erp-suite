# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

QUESTION_KINDS = [
    ("section", "Section"),
    ("yes_no", "Yes / No"),
    ("number", "Number"),
    ("text", "Text"),
    ("choice", "Single choice"),
    ("photo", "Photos"),
]
YES_NO = [("yes", "Yes"), ("no", "No")]


class FsmWorksheetTemplate(models.Model):
    """R4-R10: a named, ordered list of questions for one kind of job."""

    _name = "fsm.worksheet.template"
    _description = "Field Service Worksheet Template"
    _order = "sequence, id"

    name = fields.Char(required=True, size=100, translate=True)
    active = fields.Boolean(default=False)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    sequence = fields.Integer(default=10)
    order_type_ids = fields.Many2many("fsm.order.type", string="Order Types")
    category_ids = fields.Many2many("fsm.category", string="Categories")
    question_ids = fields.One2many(
        "fsm.worksheet.question", "template_id", string="Questions", copy=True
    )
    note = fields.Text(string="Internal Notes")
    used = fields.Boolean(
        string="Used on Orders",
        readonly=True,
        copy=False,
        help="Set once the template has been copied into a worksheet.",
    )

    @api.constrains("active", "company_id")
    def _check_retention_chosen(self):
        """R9: a template cannot be active while legal choice L1 of its
        company is empty."""
        for template in self:
            if template.active and not template.company_id.fsm_worksheet_retention:
                raise ValidationError(
                    self.env._(
                        "Before activating templates, a manager must choose the "
                        "retention period in Settings > Field Service."
                    )
                )

    def copy(self, default=None):
        """R8: a copy's conditions refer to its own questions."""
        copies = super().copy(default)
        for template, copy in zip(self, copies, strict=True):
            old = template.question_ids.sorted(lambda q: (q.sequence, q.id))
            new = copy.question_ids.sorted(lambda q: (q.sequence, q.id))
            question_of = dict(zip(old, new, strict=True))
            option_of = {}
            for question in old:
                option_of.update(
                    zip(
                        question.option_ids,
                        question_of[question].option_ids,
                        strict=True,
                    )
                )
            for question in old.filtered("condition_question_id"):
                question_of[question].write(
                    {
                        "condition_question_id": question_of[
                            question.condition_question_id
                        ].id,
                        "condition_option_id": option_of.get(
                            question.condition_option_id,
                            self.env["fsm.worksheet.question.option"],
                        ).id,
                    }
                )
        return copies

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        """R10: a template copied into any worksheet cannot be deleted."""
        if any(template.used for template in self):
            raise UserError(
                self.env._(
                    "This template has already been used on orders; archive it "
                    "instead of deleting it."
                )
            )


class FsmWorksheetQuestion(models.Model):
    """R6-R8: one question of a worksheet template."""

    _name = "fsm.worksheet.question"
    _description = "Field Service Worksheet Question"
    _order = "sequence, id"

    template_id = fields.Many2one(
        "fsm.worksheet.template", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="template_id.company_id", store=True)
    sequence = fields.Integer(default=10)
    kind = fields.Selection(QUESTION_KINDS, required=True, default="yes_no")
    label = fields.Char(string="Question", required=True, size=200, translate=True)
    help = fields.Char(size=500, translate=True)
    required = fields.Boolean()
    number_min = fields.Float(string="Minimum")
    number_min_set = fields.Boolean(string="Has a Minimum")
    number_max = fields.Float(string="Maximum")
    number_max_set = fields.Boolean(string="Has a Maximum")
    number_digits = fields.Integer(string="Decimals", default=0)
    unit = fields.Char(size=20)
    text_max = fields.Integer(string="Maximum Length", default=500)
    photo_min = fields.Integer(string="Minimum Photos", default=1)
    photo_max = fields.Integer(string="Maximum Photos", default=3)
    option_ids = fields.One2many(
        "fsm.worksheet.question.option", "question_id", string="Options", copy=True
    )
    condition_question_id = fields.Many2one(
        "fsm.worksheet.question",
        string="Show Only If",
        ondelete="set null",
        copy=False,
        domain="[('template_id', '=', template_id), "
        "('kind', 'in', ('yes_no', 'choice')), ('id', '!=', id)]",
    )
    condition_source_kind = fields.Selection(
        related="condition_question_id.kind", string="Kind of the Condition"
    )
    condition_yes_no = fields.Selection(YES_NO, string="Expected Answer")
    condition_option_id = fields.Many2one(
        "fsm.worksheet.question.option",
        string="Expected Option",
        ondelete="set null",
        copy=False,
        domain="[('question_id', '=', condition_question_id)]",
    )

    @api.constrains(
        "kind",
        "required",
        "number_min",
        "number_min_set",
        "number_max",
        "number_max_set",
        "number_digits",
        "text_max",
        "photo_min",
        "photo_max",
        "option_ids",
    )
    def _check_settings(self):
        """R7: the settings of each kind of question."""
        for question in self:
            question._check_question_settings()

    def _check_question_settings(self):
        self.ensure_one()
        if self.kind == "section" and self.required:
            raise ValidationError(self.env._("A section cannot be required."))
        if self.kind == "number":
            if not 0 <= self.number_digits <= 3:
                raise ValidationError(self.env._("Decimals must be between 0 and 3."))
            if (
                self.number_min_set
                and self.number_max_set
                and self.number_min > self.number_max
            ):
                raise ValidationError(
                    self.env._("The minimum cannot be greater than the maximum.")
                )
        if self.kind == "text" and not 1 <= self.text_max <= 2000:
            raise ValidationError(
                self.env._("The maximum length must be between 1 and 2000 characters.")
            )
        if self.kind == "choice":
            labels = [
                (option.label or "").strip().lower() for option in self.option_ids
            ]
            if len(labels) < 2 or len(set(labels)) != len(labels) or "" in labels:
                raise ValidationError(
                    self.env._(
                        "A single-choice question needs at least two different options."
                    )
                )
        if self.kind == "photo":
            if not (1 <= self.photo_min <= 10 and 1 <= self.photo_max <= 10):
                raise ValidationError(
                    self.env._("The number of photos must be between 1 and 10.")
                )
            if self.photo_min > self.photo_max:
                raise ValidationError(
                    self.env._(
                        "The minimum number of photos cannot be greater than the "
                        "maximum."
                    )
                )

    @api.constrains(
        "condition_question_id",
        "condition_yes_no",
        "condition_option_id",
        "sequence",
        "kind",
        "template_id",
    )
    def _check_conditions(self):
        """R8: a condition refers to an earlier yes/no or single-choice
        question of the same template, with an expected value of it."""
        for template in self.template_id:
            questions = template.question_ids.sorted(lambda q: (q.sequence, q.id))
            position = {question: index for index, question in enumerate(questions)}
            for question in questions.filtered("condition_question_id"):
                source = question.condition_question_id
                valid = (
                    source in position
                    and position[source] < position[question]
                    and source.kind in ("yes_no", "choice")
                    and (
                        question.condition_yes_no
                        if source.kind == "yes_no"
                        else question.condition_option_id in source.option_ids
                        and question.condition_option_id
                    )
                )
                if not valid:
                    raise ValidationError(
                        self.env._(
                            "The condition must refer to an earlier Yes / No or "
                            "Single choice question."
                        )
                    )

    @api.onchange("condition_question_id")
    def _onchange_condition_question_id(self):
        self.condition_yes_no = False
        self.condition_option_id = False


class FsmWorksheetQuestionOption(models.Model):
    """R7: one option of a single-choice question."""

    _name = "fsm.worksheet.question.option"
    _description = "Field Service Worksheet Question Option"
    _order = "sequence, id"

    question_id = fields.Many2one(
        "fsm.worksheet.question", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    label = fields.Char(required=True, size=100, translate=True)

    @api.constrains("label", "question_id")
    def _check_question_options(self):
        """R7: the question's options stay distinct."""
        for question in self.question_id:
            question._check_question_settings()
