# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResourceBookingType(models.Model):
    _inherit = "resource.booking.type"

    question_ids = fields.One2many(
        comodel_name="resource.booking.question",
        inverse_name="type_id",
        string="Questions",
        copy=True,
    )
