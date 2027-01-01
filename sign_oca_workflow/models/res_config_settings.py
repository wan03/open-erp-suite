# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup, escape

from odoo import api, fields, models

from . import legal


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R105, R106: the legal choices, with their history.
    sign_workflow_agreement_basis = fields.Selection(
        related="company_id.sign_workflow_agreement_basis", readonly=False
    )
    sign_workflow_technical_data = fields.Selection(
        related="company_id.sign_workflow_technical_data", readonly=False
    )
    sign_workflow_certificate_party_data = fields.Selection(
        related="company_id.sign_workflow_certificate_party_data", readonly=False
    )
    sign_workflow_retention = fields.Selection(
        related="company_id.sign_workflow_retention", readonly=False
    )
    sign_workflow_retention_years = fields.Integer(
        related="company_id.sign_workflow_retention_years", readonly=False
    )
    sign_workflow_retention_rule = fields.Char(
        related="company_id.sign_workflow_retention_rule", readonly=False
    )
    sign_workflow_decision_note = fields.Char(
        string="Note on the decision",
        help="Kept with the change of a legal choice in the history of decisions.",
    )
    sign_workflow_sources = fields.Html(
        string="Options and sources", compute="_compute_sign_workflow_sources"
    )
    # R145: defaults.
    sign_workflow_validity_days = fields.Integer(
        related="company_id.sign_workflow_validity_days", readonly=False
    )
    sign_workflow_reminder_interval = fields.Integer(
        related="company_id.sign_workflow_reminder_interval", readonly=False
    )
    sign_workflow_reminder_limit = fields.Integer(
        related="company_id.sign_workflow_reminder_limit", readonly=False
    )
    sign_workflow_otp_channel = fields.Selection(
        related="company_id.sign_workflow_otp_channel", readonly=False
    )
    sign_workflow_stamp_pages = fields.Boolean(
        related="company_id.sign_workflow_stamp_pages", readonly=False
    )
    sign_workflow_download_days = fields.Integer(
        related="company_id.sign_workflow_download_days", readonly=False
    )
    sign_workflow_statement_id = fields.Many2one(
        related="company_id.sign_workflow_statement_id"
    )

    @api.model_create_multi
    def create(self, vals_list):
        note = next(
            (v.get("sign_workflow_decision_note") for v in vals_list if v), False
        )
        settings = self.with_context(sign_workflow_decision_note=note) if note else self
        return super(ResConfigSettings, settings).create(vals_list)

    def _compute_sign_workflow_sources(self):
        """R106: each option with its label, effect and sources."""
        for settings in self:
            settings.sign_workflow_sources = self._sign_workflow_sources_html()

    @api.model
    def _sign_workflow_sources_html(self):
        effects = legal.effects(self.env)
        sources = legal.sources(self.env)
        parts = [Markup("<p><em>%s</em></p>") % escape(legal.advice(self.env))]
        for setting, (field_name, options) in legal.SETTINGS.items():
            field = self.env["res.company"]._fields[field_name]
            title = field._description_string(self.env)
            labels = dict(field._description_selection(self.env))
            parts.append(Markup("<h6>%s</h6><ul>") % escape(title))
            for value, _label in options:
                label = labels[value]
                parts.append(
                    Markup("<li><strong>%s</strong>: %s <br/><small>%s</small></li>")
                    % (
                        escape(str(label)),
                        escape(effects[setting][value]),
                        escape(sources[setting][value]),
                    )
                )
            parts.append(Markup("</ul>"))
        return Markup("").join(parts)

    def action_sign_workflow_consent_texts(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "sign_oca_workflow.action_consent_text"
        )

    def action_sign_workflow_decisions(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "sign_oca_workflow.action_legal_decision"
        )

    def action_sign_workflow_statements(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "sign_oca_workflow.action_certificate_statement"
        )
