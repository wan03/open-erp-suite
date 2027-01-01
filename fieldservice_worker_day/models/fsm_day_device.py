# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FsmDayDevice(models.Model):
    """R95: what a phone last said about itself."""

    _name = "fsm.day.device"
    _description = "Technician Phone"
    _order = "last_seen desc, id desc"
    _rec_name = "device_id"

    user_id = fields.Many2one(
        "res.users", string="Technician", required=True, index=True, readonly=True
    )
    device_id = fields.Char(string="Device", required=True, readonly=True)
    app_version = fields.Char(readonly=True)
    last_seen = fields.Datetime(string="Last Connection", readonly=True)
    pending_count = fields.Integer(string="Unsent Changes", readonly=True)
    user_agent = fields.Char(string="Browser", readonly=True)
    offset_seconds = fields.Integer(
        string="Clock Offset (seconds)",
        readonly=True,
        help="Server time minus phone time at the last sending (R60).",
    )
    pending_order_ids = fields.One2many(
        "fsm.day.order.pending", "device_id", string="Unsent Changes per Order"
    )

    _user_device_uniq = models.Constraint(
        "UNIQUE(user_id, device_id)", "A phone is kept once per technician."
    )


class FsmDayOrderPending(models.Model):
    """R95: per phone and order, the unsent changes the phone reported."""

    _name = "fsm.day.order.pending"
    _description = "Unsent Phone Changes of an Order"
    _order = "reported_at desc, id desc"

    device_id = fields.Many2one(
        "fsm.day.device",
        string="Phone",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    user_id = fields.Many2one(
        related="device_id.user_id", string="Technician", store=True
    )
    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    pending_count = fields.Integer(string="Unsent Changes", readonly=True)
    oldest_pending_device_time = fields.Datetime(
        string="Oldest Unsent (phone time)", readonly=True
    )
    oldest_pending_at = fields.Datetime(
        string="Oldest Unsent",
        readonly=True,
        help="The phone time of the oldest unsent change, corrected by the "
        "phone's clock offset (R60).",
    )
    reported_at = fields.Datetime(readonly=True)

    _device_order_uniq = models.Constraint(
        "UNIQUE(device_id, order_id)", "One line per phone and order."
    )
