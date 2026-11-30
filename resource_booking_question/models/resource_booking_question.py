# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

ANSWER_TYPES = [
    ("line", "One line of text"),
    ("text", "Several lines of text"),
    ("choice", "One option"),
    ("choices", "Any number of options"),
]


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
    name = fields.Char(string="Label", required=True, translate=True)
    answer_type = fields.Selection(
        selection=ANSWER_TYPES, string="Answer kind", required=True, default="line"
    )
    required = fields.Boolean()
    help_text = fields.Text(string="Hint", translate=True)
    option_ids = fields.One2many(
        comodel_name="resource.booking.question.option",
        inverse_name="question_id",
        string="Options",
        copy=True,
    )
    active = fields.Boolean(default=True)
