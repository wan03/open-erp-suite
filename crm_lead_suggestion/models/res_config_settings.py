# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models

from .language_model_legal_choice import DISCLOSURE_CODE
from .res_company import PERSONAL_FIELDS, SENDABLE_FIELDS

# R120: written to the company in one write, so that the switch and what it
# needs (R121) can be set in the same save of the settings.
SETTING_FIELDS = (
    "lead_suggestion_enabled",
    "lead_suggestion_provider_id",
    "lead_suggestion_field_ids",
    "lead_suggestion_personal_field_ids",
    "lead_suggestion_send_messages",
    "lead_suggestion_max_messages",
    "lead_suggestion_max_message_chars",
    "lead_suggestion_max_total_chars",
    "lead_suggestion_include_notes",
    "lead_suggestion_attachment_names",
    "lead_suggestion_mask",
    "lead_suggestion_mailing_optout",
    "lead_suggestion_reuse_days",
    "lead_suggestion_allow_regenerate",
    "lead_suggestion_default_reply_lang",
    "lead_suggestion_disclosure",
    "lead_suggestion_disclosure_text",
    "lead_suggestion_retention_days",
)


def _setting(name, field_type, *args, **kwargs):
    """A settings field that shows the company's ``name``.

    Each field has its own compute: Odoo does not compute, while creating a
    record, the fields that share a compute with a field given a value, so a
    shared one would write empty values over the company's. All of them share
    one inverse, so that the company gets one write (R121).
    """

    @api.depends("company_id")
    def _compute_setting(self):
        for settings in self:
            settings[name] = settings.company_id[name]

    return field_type(
        *args,
        compute=_compute_setting,
        inverse="_inverse_lead_suggestion_settings",
        readonly=False,
        **kwargs,
    )


def _company_selection(name):
    def selection(self):
        return self.env["res.company"]._fields[name]._description_selection(self.env)

    return selection


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    lead_suggestion_enabled = _setting(
        "lead_suggestion_enabled",
        fields.Boolean,
        string="Suggestions on opportunities",
    )
    lead_suggestion_provider_id = _setting(
        "lead_suggestion_provider_id",
        fields.Many2one,
        "language.model.provider",
        string="Provider",
    )
    lead_suggestion_field_ids = _setting(
        "lead_suggestion_field_ids",
        fields.Many2many,
        "ir.model.fields",
        string="Opportunity data that is sent",
        domain=[("model", "=", "crm.lead"), ("name", "in", SENDABLE_FIELDS)],
    )
    lead_suggestion_personal_field_ids = _setting(
        "lead_suggestion_personal_field_ids",
        fields.Many2many,
        "ir.model.fields",
        string="Contact data that is sent",
        domain=[("model", "=", "crm.lead"), ("name", "in", PERSONAL_FIELDS)],
    )
    lead_suggestion_send_messages = _setting(
        "lead_suggestion_send_messages",
        fields.Boolean,
        string="Send the conversation",
    )
    lead_suggestion_max_messages = _setting(
        "lead_suggestion_max_messages",
        fields.Integer,
        string="Maximum number of messages",
    )
    lead_suggestion_max_message_chars = _setting(
        "lead_suggestion_max_message_chars",
        fields.Integer,
        string="Maximum characters per message",
    )
    lead_suggestion_max_total_chars = _setting(
        "lead_suggestion_max_total_chars",
        fields.Integer,
        string="Maximum characters of the conversation",
    )
    lead_suggestion_include_notes = _setting(
        "lead_suggestion_include_notes",
        fields.Boolean,
        string="Include internal notes",
    )
    lead_suggestion_attachment_names = _setting(
        "lead_suggestion_attachment_names",
        fields.Boolean,
        string="Include the names of attachments (never their content)",
    )
    lead_suggestion_mask = _setting(
        "lead_suggestion_mask",
        fields.Boolean,
        string="Mask names, e-mail addresses, phone numbers and identity numbers",
    )
    lead_suggestion_mailing_optout = _setting(
        "lead_suggestion_mailing_optout",
        fields.Boolean,
        string="Treat e-mail and phone unsubscriptions as an exclusion",
    )
    lead_suggestion_reuse_days = _setting(
        "lead_suggestion_reuse_days",
        fields.Integer,
        string="Reuse the suggestion if the data does not change (days)",
    )
    lead_suggestion_allow_regenerate = _setting(
        "lead_suggestion_allow_regenerate",
        fields.Boolean,
        string="Allow generating again with the same data",
    )
    lead_suggestion_default_reply_lang = _setting(
        "lead_suggestion_default_reply_lang",
        fields.Selection,
        selection=_company_selection("lead_suggestion_default_reply_lang"),
        string="Language of the draft if the customer speaks neither Spanish nor "
        "English",
    )
    lead_suggestion_disclosure = _setting(
        "lead_suggestion_disclosure",
        fields.Selection,
        selection=_company_selection("lead_suggestion_disclosure"),
        string="Notice on draft replies",
    )
    lead_suggestion_disclosure_text = _setting(
        "lead_suggestion_disclosure_text",
        fields.Char,
        string="Notice text",
    )
    lead_suggestion_retention_days = _setting(
        "lead_suggestion_retention_days",
        fields.Integer,
        string="Keep suggestions (days)",
    )
    lead_suggestion_disclosure_chosen = fields.Char(
        compute="_compute_lead_suggestion_disclosure_chosen"
    )
    # R120, R31: masking is forced on, and read-only, under L1 "dissociated".
    lead_suggestion_mask_forced = fields.Boolean(
        compute="_compute_lead_suggestion_mask_forced"
    )

    @api.depends("language_model_personal_data_basis")
    def _compute_lead_suggestion_mask_forced(self):
        for settings in self:
            settings.lead_suggestion_mask_forced = (
                settings.language_model_personal_data_basis == "dissociated"
            )

    def _inverse_lead_suggestion_settings(self):
        for settings in self:
            company = settings.company_id
            values = {}
            for name in SETTING_FIELDS:
                value = settings[name]
                if value == company[name]:
                    continue
                field = self._fields[name]
                if field.type == "many2one":
                    value = value.id
                elif field.type == "many2many":
                    value = [fields.Command.set(value.ids)]
                values[name] = value
            if values:
                company.write(values)

    @api.depends("company_id")
    def _compute_lead_suggestion_disclosure_chosen(self):
        Choice = self.env["language.model.legal.choice"]
        for settings in self:
            settings.lead_suggestion_disclosure_chosen = Choice._chosen_text(
                settings.company_id, DISCLOSURE_CODE
            )
