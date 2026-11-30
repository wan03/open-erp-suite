# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    answer_ids = fields.One2many(
        comodel_name="resource.booking.answer",
        inverse_name="booking_id",
        string="Answers",
        copy=False,
    )
