# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    seat_count = fields.Integer(string="Seats", default=1, tracking=True)
