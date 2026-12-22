# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResourceBookingReminder(models.Model):
    """A reminder email sent some hours before each booking of a type
    (R62)."""

    _name = "resource.booking.reminder"
    _description = "Booking reminder email"
    _order = "type_id, hours_before desc, id"
    _rec_name = "hours_before"

    _hours_before_positive = models.Constraint(
        "CHECK (hours_before > 0)",
        "A reminder is sent a positive number of hours before the booking.",
    )
    _unique_hours_per_type = models.Constraint(
        "UNIQUE(type_id, hours_before)",
        "A booking type has only one reminder for a given number of hours.",
    )

    type_id = fields.Many2one(
        comodel_name="resource.booking.type",
        string="Booking type",
        required=True,
        index=True,
        ondelete="cascade",
    )
    hours_before = fields.Float(
        required=True,
        default=24.0,
        help="How long before the start of the booking the reminder is sent.",
    )
