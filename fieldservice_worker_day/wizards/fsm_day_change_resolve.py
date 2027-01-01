# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FsmDayChangeResolve(models.TransientModel):
    """R88: «Marcar como resuelto» asks for a note."""

    _name = "fsm.day.change.resolve"
    _description = "Resolve a Phone Change Not Applied"

    change_ids = fields.Many2many("fsm.day.change", string="Changes")
    note = fields.Text(required=True)

    def action_resolve(self):
        self.ensure_one()
        self.change_ids._fsm_day_resolve(self.note)
        return {"type": "ir.actions.act_window_close"}
