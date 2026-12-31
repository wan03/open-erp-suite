# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .fsm_worksheet_template import QUESTION_KINDS, YES_NO

ANSWER_ORIGINS = [("office", "Office"), ("phone", "Phone")]


class FsmWorksheet(models.Model):
    """R12-R17, R29: the copy of a template attached to one order."""

    _name = "fsm.worksheet"
    _description = "Field Service Worksheet"
    _rec_name = "template_name"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    template_id = fields.Many2one(
        "fsm.worksheet.template", ondelete="set null", readonly=True
    )
    template_name = fields.Char(readonly=True)
    line_ids = fields.One2many("fsm.worksheet.line", "worksheet_id", string="Lines")
    retention_until = fields.Date(string="Keep Until", readonly=True, copy=False)

    _order_uniq = models.Constraint(
        "UNIQUE(order_id)", "An order has at most one worksheet."
    )


class FsmWorksheetLine(models.Model):
    """R13, R18-R22: one question copied into a worksheet, with its answer."""

    _name = "fsm.worksheet.line"
    _description = "Field Service Worksheet Line"
    _order = "sequence, id"
    _rec_name = "label"

    worksheet_id = fields.Many2one(
        "fsm.worksheet", required=True, ondelete="cascade", index=True
    )
    order_id = fields.Many2one(
        related="worksheet_id.order_id", store=True, index=True, string="Order"
    )
    company_id = fields.Many2one(related="worksheet_id.company_id", store=True)
    # The question, copied (R13)
    sequence = fields.Integer(readonly=True)
    kind = fields.Selection(QUESTION_KINDS, required=True, readonly=True)
    label = fields.Char(string="Question", readonly=True)
    help = fields.Char(readonly=True)
    required = fields.Boolean(readonly=True)
    number_min = fields.Float(string="Minimum", readonly=True)
    number_min_set = fields.Boolean(string="Has a Minimum", readonly=True)
    number_max = fields.Float(string="Maximum", readonly=True)
    number_max_set = fields.Boolean(string="Has a Maximum", readonly=True)
    number_digits = fields.Integer(string="Decimals", readonly=True)
    unit = fields.Char(readonly=True)
    text_max = fields.Integer(string="Maximum Length", readonly=True)
    photo_min = fields.Integer(string="Minimum Photos", readonly=True)
    photo_max = fields.Integer(string="Maximum Photos", readonly=True)
    option_ids = fields.One2many(
        "fsm.worksheet.line.option", "line_id", string="Options", readonly=True
    )
    condition_line_id = fields.Many2one(
        "fsm.worksheet.line", string="Show Only If", readonly=True, ondelete="set null"
    )
    condition_yes_no = fields.Selection(
        YES_NO, string="Expected Answer", readonly=True
    )
    condition_option_id = fields.Many2one(
        "fsm.worksheet.line.option",
        string="Expected Option",
        readonly=True,
        ondelete="set null",
    )
    # The answer (R19, R20)
    value_yes_no = fields.Selection(YES_NO, string="Yes / No Answer")
    value_number = fields.Float(string="Number Answer")
    value_number_set = fields.Boolean(string="Number Answered")
    value_text = fields.Text(string="Text Answer")
    value_option_id = fields.Many2one(
        "fsm.worksheet.line.option",
        string="Chosen Option",
        ondelete="restrict",
        domain="[('line_id', '=', id)]",
    )
    photo_ids = fields.Many2many(
        "ir.attachment",
        "fsm_worksheet_line_photo_rel",
        "line_id",
        "attachment_id",
        string="Photos",
    )
    answered_by = fields.Many2one("res.users", readonly=True)
    answered_on = fields.Datetime(readonly=True)
    answer_origin = fields.Selection(ANSWER_ORIGINS, string="Origin", readonly=True)
    version = fields.Integer(readonly=True, default=0)
    visible = fields.Boolean(default=True)
    is_answered = fields.Boolean()
    photo_count = fields.Integer()


class FsmWorksheetLineOption(models.Model):
    """R13: an option copied from the question into the line."""

    _name = "fsm.worksheet.line.option"
    _description = "Field Service Worksheet Line Option"
    _order = "sequence, id"
    _rec_name = "label"

    line_id = fields.Many2one(
        "fsm.worksheet.line", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer()
    label = fields.Char(required=True)


class FsmWorksheetAnswerLog(models.Model):
    """R21: one change of an answer. Read-only for everyone."""

    _name = "fsm.worksheet.answer.log"
    _description = "Field Service Worksheet Answer History"
    _order = "date desc, id desc"

    line_id = fields.Many2one(
        "fsm.worksheet.line", ondelete="set null", index=True, readonly=True
    )
    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    question = fields.Char(readonly=True)
    old_value = fields.Text(readonly=True)
    new_value = fields.Text(readonly=True)
    user_id = fields.Many2one("res.users", readonly=True)
    date = fields.Datetime(readonly=True)
    origin = fields.Selection(ANSWER_ORIGINS, readonly=True)
