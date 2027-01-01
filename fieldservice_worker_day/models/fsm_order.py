# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from pytz import timezone, utc

from odoo import api, fields, models


def own_person_domain(user):
    """R37: an active worker whose partner has ``user`` among its users."""
    return [("active", "=", True), ("partner_id.user_ids", "in", user.ids)]


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    fsm_day_interval_ids = fields.One2many(
        "fsm.day.interval", "order_id", string="Technician Time"
    )
    fsm_day_material_ids = fields.One2many(
        "fsm.day.material", "order_id", string="Materials Used"
    )
    fsm_day_signature_ids = fields.One2many(
        "fsm.day.signature", "order_id", string="On-site Signatures"
    )
    fsm_day_unapplied_change_ids = fields.One2many(
        "fsm.day.change",
        "order_id",
        string="Phone Changes Not Applied",
        domain=[("state", "=", "rejected"), ("resolved", "=", False)],
    )
    fsm_day_checkpoint_ids = fields.One2many(
        "fsm.day.checkpoint", "order_id", string="Location at Start and Completion"
    )
    fsm_day_pending_ids = fields.One2many(
        "fsm.day.order.pending", "order_id", string="Unsent Phone Changes"
    )
    fsm_day_has_unapplied = fields.Boolean(
        string="Has phone changes not applied",
    )
    fsm_day_has_review = fields.Boolean(
        string="Has time to review",
    )
    fsm_day_show_checkpoints = fields.Boolean(
        string="Keeps Technician Location"
    )
    fsm_day_completed_at = fields.Datetime(
        string="Completed on", readonly=True, copy=False
    )
    fsm_day_notes_from_phone = fields.Boolean(
        string="Closing Notes from the Phone", readonly=True, copy=False
    )

    def _fsm_day_supersede_signature(self, signatures=None):
        return True

    @api.model
    def _fsm_day_worker(self, user):
        return self.env["fsm.person"]
