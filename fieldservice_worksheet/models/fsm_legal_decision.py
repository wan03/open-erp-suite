# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class FsmLegalDecision(models.Model):
    """R34: one change of a legal choice. Read-only for everyone, never
    deleted. ``fieldservice_worker_day`` adds its settings to ``setting``
    with ``selection_add``."""

    _name = "fsm.legal.decision"
    _description = "Field Service Legal Decision"
    _order = "date desc, id desc"

    company_id = fields.Many2one(
        "res.company", required=True, ondelete="restrict", index=True, readonly=True
    )
    setting = fields.Selection(
        [("fsm_worksheet_retention", "Minimum retention of worksheets")],
        required=True,
        readonly=True,
    )
    old_value = fields.Char(readonly=True)
    new_value = fields.Char(readonly=True)
    old_display = fields.Text(string="Old Choice", readonly=True)
    new_display = fields.Text(string="New Choice", readonly=True)
    sources_text = fields.Text(string="Sources", readonly=True)
    user_id = fields.Many2one("res.users", readonly=True)
    date = fields.Datetime(readonly=True)
    note = fields.Text(readonly=True)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R34: decisions are never deleted, not even by code with sudo."""
        raise UserError(self.env._("Legal decisions are kept; they cannot be deleted."))
