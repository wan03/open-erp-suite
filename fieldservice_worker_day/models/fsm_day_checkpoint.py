# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

CHECKPOINT_EVENTS = [("start", "Start"), ("complete", "Completion")]


class FsmDayCheckpoint(models.Model):
    """R104, R105: the technician's position when an order was started or
    completed; kept only when legal choice L2 is «events»."""

    _name = "fsm.day.checkpoint"
    _description = "Technician Location at Start and Completion"
    _order = "device_time desc, id desc"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    user_id = fields.Many2one("res.users", string="Technician", readonly=True)
    event = fields.Selection(CHECKPOINT_EVENTS, required=True, readonly=True)
    latitude = fields.Float(digits=(10, 7), readonly=True)
    longitude = fields.Float(digits=(10, 7), readonly=True)
    accuracy_m = fields.Float(string="Accuracy (m)", readonly=True)
    available = fields.Boolean(string="Location Available", readonly=True)
    device_time = fields.Datetime(string="Time", readonly=True)
    received_at = fields.Datetime(readonly=True)
