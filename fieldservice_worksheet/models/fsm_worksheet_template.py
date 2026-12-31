# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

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
        domain="[('template_id', '=', template_id), "
        "('kind', 'in', ('yes_no', 'choice')), ('id', '!=', id)]",
    )
    condition_kind = fields.Selection(related="condition_question_id.kind")
    condition_yes_no = fields.Selection(YES_NO, string="Expected Answer")
    condition_option_id = fields.Many2one(
        "fsm.worksheet.question.option",
        string="Expected Option",
        ondelete="set null",
        domain="[('question_id', '=', condition_question_id)]",
    )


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
