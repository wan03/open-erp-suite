# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResourceBookingQuestionOption(models.Model):
    _name = "resource.booking.question.option"
    _description = "Option of a booking question"
    _order = "sequence, id"

    question_id = fields.Many2one(
        comodel_name="resource.booking.question",
        string="Question",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
