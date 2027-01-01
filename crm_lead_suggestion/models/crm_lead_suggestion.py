# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Suggestions kept for an opportunity (spec crm_lead_suggestion R150, R154,
R124, R160)."""

from datetime import timedelta

from odoo import api, fields, models

FEEDBACK_REASONS = [
    ("wrong", "Wrong information"),
    ("irrelevant", "Does not apply to this opportunity"),
    ("tone", "Wrong tone or style"),
    ("language", "Wrong language"),
    ("unsafe", "Inappropriate or suspicious content"),
    ("other", "Other reason"),
]


class CrmLeadSuggestion(models.Model):
    _name = "crm.lead.suggestion"
    _description = "Suggestion on an opportunity"
    _order = "date desc, id desc"
    _rec_name = "lead_id"
    _check_company_auto = True

    lead_id = fields.Many2one(
        "crm.lead",
        string="Opportunity",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True
    )
    user_id = fields.Many2one(
        "res.users", string="Requested by", index=True, readonly=True
    )
    date = fields.Datetime(
        required=True, default=fields.Datetime.now, index=True, readonly=True
    )
    provider_id = fields.Many2one(
        "language.model.provider",
        ondelete="set null",
        readonly=True,
    )
    model_name = fields.Char(string="Model", readonly=True)
    prompt_version = fields.Integer(readonly=True)
    input_hash = fields.Char(readonly=True)
    request_log_id = fields.Many2one(
        "language.model.request",
        string="Request log row",
        ondelete="set null",
        readonly=True,
    )
    # R135: plain text only, never HTML.
    next_step = fields.Text()
    summary = fields.Text(string="Summary of the conversation")
    reply = fields.Text(string="Draft reply")
    reply_lang = fields.Selection(
        [("es", "Spanish"), ("en", "English")],
        string="Language of the reply",
        readonly=True,
    )
    reply_used = fields.Boolean(string="Reply used", readonly=True)
    activity_created = fields.Boolean(readonly=True)
    feedback = fields.Selection(
        [("useful", "Useful"), ("not_useful", "Not useful")],
        string="Rating",
        readonly=True,
    )
    feedback_reason = fields.Selection(FEEDBACK_REASONS, string="Reason", readonly=True)
    feedback_note = fields.Text(string="Note", readonly=True)
    feedback_user_id = fields.Many2one("res.users", string="Rated by", readonly=True)
    feedback_date = fields.Datetime(string="Rated on", readonly=True)
    # R160
    team_id = fields.Many2one(
        related="lead_id.team_id", string="Sales Team", store=True
    )
    is_used = fields.Integer(
        string="Used", compute="_compute_figures", store=True, aggregator="sum"
    )
    is_not_useful = fields.Integer(
        string="Not useful",
        compute="_compute_figures",
        store=True,
        aggregator="sum",
    )

    @api.depends("reply_used", "activity_created", "feedback")
    def _compute_figures(self):
        for suggestion in self:
            suggestion.is_used = int(
                suggestion.reply_used or suggestion.activity_created
            )
            suggestion.is_not_useful = int(suggestion.feedback == "not_useful")

    def _set_feedback(self, feedback, reason=False, note=False):
        """R154: replaces any earlier feedback. Never sent to the provider."""
        self.ensure_one()
        self.lead_id._suggestion_check_use()
        self.sudo().write(
            {
                "feedback": feedback,
                "feedback_reason": reason or False,
                "feedback_note": note or False,
                "feedback_user_id": self.env.user.id,
                "feedback_date": fields.Datetime.now(),
            }
        )

    @api.autovacuum
    def _gc_lead_suggestions(self):
        """R124: delete suggestions older than their company's retention, with
        their feedback (kept on the suggestion itself)."""
        now = fields.Datetime.now()
        companies = (
            self.env["res.company"]
            .sudo()
            .with_context(active_test=False)
            .search([("id", "!=", False)])
        )
        for company in companies:
            days = max(company.lead_suggestion_retention_days or 180, 7)
            old = self.sudo().search(
                [
                    ("company_id", "=", company.id),
                    ("date", "<", now - timedelta(days=days)),
                ]
            )
            old.unlink()
