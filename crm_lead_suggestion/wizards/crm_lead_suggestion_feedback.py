# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models

from ..models.crm_lead_suggestion import FEEDBACK_REASONS


class CrmLeadSuggestionFeedback(models.TransientModel):
    """R154: why a suggestion was not useful."""

    _name = "crm.lead.suggestion.feedback"
    _description = "Rating of a suggestion"

    suggestion_id = fields.Many2one(
        "crm.lead.suggestion", required=True, ondelete="cascade"
    )
    reason = fields.Selection(FEEDBACK_REASONS, required=True)
    note = fields.Text()

    def action_save(self):
        """R154: "Save" replaces any earlier rating. Never sent to the
        provider."""
        self.ensure_one()
        self.suggestion_id._set_feedback("not_useful", self.reason, self.note)
        return {"type": "ir.actions.act_window_close"}
