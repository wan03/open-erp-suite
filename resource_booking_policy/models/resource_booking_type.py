# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class ResourceBookingType(models.Model):
    _inherit = "resource.booking.type"

    booking_notice = fields.Float(string="Minimum notice", default=24.0)
    booking_horizon_days = fields.Integer(string="Booking horizon (days)", default=0)
    buffer_before = fields.Float(default=0.0)
    buffer_after = fields.Float(default=0.0)
    seats_per_slot = fields.Integer(default=1)
    max_seats_per_booking = fields.Integer(default=1)
