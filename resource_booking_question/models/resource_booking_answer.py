# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .resource_booking_question import ANSWER_TYPES


class ResourceBookingAnswer(models.Model):
    _name = "resource.booking.answer"
    _description = "Answer given when booking"
    _order = "sequence, id"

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
    question_label = fields.Char(string="Label")
    answer_type = fields.Selection(selection=ANSWER_TYPES, string="Answer kind")
    value_text = fields.Text(string="Answer")
    option_ids = fields.Many2many(
        comodel_name="resource.booking.question.option", string="Chosen options"
    )
    sequence = fields.Integer(default=10)
