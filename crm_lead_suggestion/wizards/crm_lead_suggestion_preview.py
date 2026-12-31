# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class CrmLeadSuggestionPreview(models.TransientModel):
    """R116: what a request would send, shown before sending anything."""

    _name = "crm.lead.suggestion.preview"
    _description = "Preview of what a suggestion request sends"

    lead_id = fields.Many2one("crm.lead", string="Opportunity", readonly=True)
    provider_name = fields.Char(string="Provider", readonly=True)
    location_label = fields.Char(string="Service location", readonly=True)
    field_labels = fields.Text(string="Data sent", readonly=True)
    message_count = fields.Integer(string="Messages sent", readonly=True)
    masked = fields.Boolean(string="Masking on", readonly=True)
    blocked_message = fields.Char(string="Nothing would be sent", readonly=True)
    # R116, R135: the exact texts, plain text only.
    system_text = fields.Text(string="Instructions for the model", readonly=True)
    user_text = fields.Text(string="Data and conversation", readonly=True)
