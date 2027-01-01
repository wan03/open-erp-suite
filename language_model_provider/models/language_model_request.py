# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The request log, without content (spec crm_lead_suggestion R50 to R56)."""

from datetime import timedelta

from odoo import api, fields, models

from .language_model_provider import LOCATIONS

ERROR_KIND_SELECTION = [
    ("timeout", "No answer in time"),
    ("unreachable", "Service unreachable"),
    ("auth", "Key refused"),
    ("busy", "Service busy"),
    ("server", "Service error"),
    ("config", "Invalid settings"),
    ("bad_response", "Unreadable answer"),
    ("truncated", "Incomplete answer"),
    ("tool_call", "Action requested"),
    ("refused", "Model declined"),
    ("filtered", "Content filter"),
    ("paused", "Provider paused"),
    ("budget", "Monthly limit"),
    ("not_allowed", "Not allowed"),
]


class LanguageModelRequest(models.Model):
    _name = "language.model.request"
    _description = "Language model request log"
    _order = "date desc, id desc"
    _rec_name = "purpose"

    date = fields.Datetime(
        required=True, default=fields.Datetime.now, index=True, readonly=True
    )
    user_id = fields.Many2one("res.users", required=True, index=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True
    )
    company_currency_id = fields.Many2one(
        related="company_id.currency_id", string="Company currency"
    )
    purpose = fields.Char(required=True, index=True, readonly=True)
    res_model = fields.Char(string="Document model", readonly=True)
    res_id = fields.Integer(string="Document", readonly=True)
    provider_id = fields.Many2one(
        "language.model.provider",
        ondelete="set null",
        index=True,
        readonly=True,
    )
    provider_kind = fields.Char(string="Provider kind", readonly=True)
    model_name = fields.Char(string="Model", readonly=True)
    location = fields.Selection(LOCATIONS, string="Service location", readonly=True)
    status = fields.Selection(
        [
            ("ok", "Answered"),
            ("error", "Error"),
            ("refused", "Refused"),
            ("excluded", "Excluded contact"),
            ("cache", "Answer reused"),
        ],
        required=True,
        index=True,
        readonly=True,
    )
    error_kind = fields.Selection(ERROR_KIND_SELECTION, readonly=True)
    reason = fields.Char(readonly=True)
    http_status = fields.Integer(string="HTTP status", readonly=True)
    error_code = fields.Char(readonly=True)
    sent = fields.Boolean(readonly=True, index=True)
    fields_sent = fields.Char(readonly=True)
    message_count = fields.Integer(string="Messages sent", readonly=True)
    chars_sent = fields.Integer(string="Characters sent", readonly=True)
    masked = fields.Boolean(readonly=True)
    request_hash = fields.Char(readonly=True)
    duration_ms = fields.Integer(string="Waiting time (ms)", readonly=True)
    input_tokens = fields.Integer(readonly=True)
    output_tokens = fields.Integer(readonly=True)
    tokens_estimated = fields.Boolean(readonly=True)
    cost = fields.Float(digits=(16, 6), readonly=True, aggregator="sum")
    cost_currency_id = fields.Many2one(
        "res.currency", string="Cost currency", readonly=True
    )
    cost_company = fields.Float(
        string="Cost (company currency)",
        digits=(16, 6),
        readonly=True,
        aggregator="sum",
    )

    @api.autovacuum
    def _gc_language_model_requests(self):
        """R56: delete rows older than each company's retention."""
        now = fields.Datetime.now()
        companies = (
            self.env["res.company"]
            .sudo()
            .with_context(active_test=False)
            .search([("language_model_log_retention_days", ">", 0)])
        )
        for company in companies:
            days = max(company.language_model_log_retention_days or 400, 30)
            old = (
                self.sudo()
                .with_context(active_test=False)
                .search(
                    [
                        ("company_id", "=", company.id),
                        ("date", "<", now - timedelta(days=days)),
                    ]
                )
            )
            old.unlink()
