# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

CHANGE_KINDS = [
    ("answer", "Answer"),
    ("photo", "Photo"),
    ("photo_remove", "Remove photo"),
    ("signature", "Signature"),
    ("timer_start", "Start time"),
    ("timer_stop", "Stop time"),
    ("material_add", "Add material"),
    ("material_remove", "Remove material"),
    ("notes", "Closing notes"),
    ("complete", "Complete"),
]
CHANGE_STATES = [("applied", "Applied"), ("rejected", "Not applied")]
# Section "Data": applied rows, and rejected rows once resolved, are kept this
# many days.
KEEP_DAYS = 90


class FsmDayChange(models.Model):
    """R85-R88: every change a phone sent, once per (user, change id)."""

    _name = "fsm.day.change"
    _description = "Change Sent from a Technician Phone"
    _order = "received_at desc, id desc"
    _rec_name = "client_id"

    user_id = fields.Many2one(
        "res.users", string="Technician", required=True, index=True, readonly=True
    )
    device_id = fields.Char(string="Device", readonly=True)
    client_id = fields.Char(string="Change", required=True, readonly=True)
    device_seq = fields.Integer(string="Device Sequence", readonly=True)
    order_id = fields.Many2one(
        "fsm.order", ondelete="set null", index=True, readonly=True
    )
    order_ref = fields.Integer(
        string="Order Sent",
        readonly=True,
        help="The order id the phone sent, kept even when no such order exists.",
    )
    company_id = fields.Many2one("res.company", index=True, readonly=True)
    kind = fields.Selection(CHANGE_KINDS, readonly=True)
    payload = fields.Text(readonly=True)
    device_time = fields.Datetime(string="Phone Time", readonly=True)
    received_at = fields.Datetime(readonly=True)
    offset_seconds = fields.Integer(string="Clock Offset (seconds)", readonly=True)
    state = fields.Selection(CHANGE_STATES, required=True, readonly=True)
    code = fields.Char(readonly=True)
    message = fields.Text(readonly=True)
    result = fields.Text(readonly=True)
    resolved = fields.Boolean(readonly=True, index=True)
    resolved_by = fields.Many2one("res.users", readonly=True)
    resolved_on = fields.Datetime(readonly=True)
    resolution_note = fields.Text(readonly=True)
    value_text = fields.Text(string="Value", compute="_compute_value_text")
    attachment_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Files",
        domain=[("res_model", "=", "fsm.day.change")],
        readonly=True,
    )

    _user_client_uniq = models.Constraint(
        "UNIQUE(user_id, client_id)", "A change is received once per technician."
    )

    @api.depends("kind", "payload")
    def _compute_value_text(self):
        """R88: the value of the change as text, for the office."""
        for change in self:
            change.value_text = change._fsm_day_value_text()

    def _fsm_day_payload(self):
        self.ensure_one()
        try:
            payload = json.loads(self.payload or "{}")
        except ValueError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def _fsm_day_value_text(self):
        self.ensure_one()
        payload = self._fsm_day_payload()
        kind = self.kind
        if kind == "answer":
            line = self.env["fsm.worksheet.line"].sudo().browse()
            if isinstance(payload.get("line_id"), int):
                line = line.browse(payload["line_id"]).exists()
            value = payload.get("value")
            text = "" if value is None else str(value)
            if line and line.kind == "yes_no" and value in ("yes", "no"):
                text = self.env._("Yes") if value == "yes" else self.env._("No")
            elif line and line.kind == "choice" and isinstance(value, int):
                text = line.option_ids.filtered(lambda o: o.id == value).label or text
            elif line and line.kind == "number" and line.unit and text:
                text = f"{text} {line.unit}"
            return f"{line.label}: {text}" if line else text
        if kind == "notes":
            return payload.get("text") or ""
        if kind == "material_add":
            product = self.env["product.product"].sudo().browse()
            if isinstance(payload.get("product_id"), int):
                product = product.browse(payload["product_id"]).exists()
            name = product.display_name or payload.get("description") or ""
            return f"{name} × {payload.get('quantity')}"
        if kind in ("photo", "signature"):
            name = payload.get("signer_name") or payload.get("filename") or ""
            return name
        if kind in ("photo_remove", "material_remove"):
            return str(payload.get("photo") or payload.get("material") or "")
        return ""

    def _fsm_day_resolve(self, note):
        """R88: «Marcar como resuelto», by the office, with a required
        note."""
        if not self.env.user.has_group("fieldservice.group_fsm_dispatcher"):
            raise AccessError(
                self.env._("Only dispatchers can mark phone changes as resolved.")
            )
        self.check_access("read")
        note = (note or "").strip()
        if not note:
            raise ValidationError(
                self.env._("Write a note to mark the change as resolved.")
            )
        self.sudo().write(
            {
                "resolved": True,
                "resolved_by": self.env.uid,
                "resolved_on": fields.Datetime.now(),
                "resolution_note": note,
            }
        )
        return True

    def action_fsm_day_resolve(self):
        """Open the note dialog of «Marcar como resuelto»."""
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Mark as resolved"),
            "res_model": "fsm.day.change.resolve",
            "view_mode": "form",
            "target": "new",
            "context": {"default_change_ids": [(6, 0, self.ids)]},
        }

    @api.model
    def _gc_fsm_day_changes(self):
        """Section "Data": applied rows older than 90 days, and rejected
        rows resolved more than 90 days ago, are deleted."""
        limit = fields.Datetime.now() - timedelta(days=KEEP_DAYS)
        old = self.sudo().search(
            [
                "|",
                "&",
                ("state", "=", "applied"),
                ("received_at", "<", limit),
                "&",
                ("resolved", "=", True),
                ("resolved_on", "<", limit),
            ],
            limit=10000,
        )
        self.env["ir.attachment"].sudo().search(
            [("res_model", "=", self._name), ("res_id", "in", old.ids)]
        ).unlink()
        old.unlink()
        return True
