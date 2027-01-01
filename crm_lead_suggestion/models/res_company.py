# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Company settings of the suggestions (spec crm_lead_suggestion R120 to R125)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.language_model_provider.tools.request import LanguageModelError

# R122: the fields of an opportunity that may be sent, in the order of the
# spec's table. ``user_id`` (the salesperson) is never sent.
SENDABLE_FIELDS = (
    "name",
    "stage_id",
    "expected_revenue",
    "recurring_revenue",
    "recurring_plan",
    "probability",
    "priority",
    "tag_ids",
    "date_deadline",
    "team_id",
    "source_id",
    "medium_id",
    "campaign_id",
    "lost_reason_id",
    "description",
    "lang_id",
)
# R122: the contact fields (personal data under L1 "dissociated", R31).
PERSONAL_FIELDS = (
    "partner_name",
    "contact_name",
    "function",
    "email_from",
    "phone",
    "street",
    "street2",
    "city",
    "zip",
    "state_id",
    "country_id",
    "website",
)
# R120
DEFAULT_FIELDS = (
    "name",
    "stage_id",
    "expected_revenue",
    "probability",
    "priority",
    "tag_ids",
    "date_deadline",
)
# R120: (field, minimum, maximum or None).
RANGES = (
    ("lead_suggestion_max_messages", 1, 50),
    ("lead_suggestion_max_message_chars", 200, 20000),
    ("lead_suggestion_max_total_chars", 1000, 100000),
    ("lead_suggestion_reuse_days", 0, None),
    ("lead_suggestion_retention_days", 7, None),
)


class ResCompany(models.Model):
    _inherit = "res.company"

    def _default_lead_suggestion_fields(self):
        return (
            self.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", "crm.lead"), ("name", "in", DEFAULT_FIELDS)])
            .ids
        )

    lead_suggestion_enabled = fields.Boolean(
        string="Suggestions on opportunities",
        default=False,
    )
    lead_suggestion_provider_id = fields.Many2one(
        "language.model.provider",
        string="Provider",
        ondelete="restrict",
    )
    lead_suggestion_field_ids = fields.Many2many(
        "ir.model.fields",
        "res_company_lead_suggestion_field_rel",
        "company_id",
        "field_id",
        string="Opportunity data that is sent",
        domain=[("model", "=", "crm.lead"), ("name", "in", SENDABLE_FIELDS)],
        default=lambda self: self._default_lead_suggestion_fields(),
    )
    lead_suggestion_personal_field_ids = fields.Many2many(
        "ir.model.fields",
        "res_company_lead_suggestion_personal_field_rel",
        "company_id",
        "field_id",
        string="Contact data that is sent",
        domain=[("model", "=", "crm.lead"), ("name", "in", PERSONAL_FIELDS)],
    )
    lead_suggestion_send_messages = fields.Boolean(
        string="Send the conversation",
        default=True,
    )
    lead_suggestion_max_messages = fields.Integer(
        string="Maximum number of messages",
        default=10,
    )
    lead_suggestion_max_message_chars = fields.Integer(
        string="Maximum characters per message",
        default=2000,
    )
    lead_suggestion_max_total_chars = fields.Integer(
        string="Maximum characters of the conversation",
        default=12000,
    )
    lead_suggestion_include_notes = fields.Boolean(
        string="Include internal notes",
        default=False,
    )
    lead_suggestion_attachment_names = fields.Boolean(
        string="Include the names of attachments (never their content)",
        default=False,
    )
    lead_suggestion_mask = fields.Boolean(
        string="Mask names, e-mail addresses, phone numbers and identity numbers",
        default=True,
    )
    lead_suggestion_mailing_optout = fields.Boolean(
        string="Treat e-mail and phone unsubscriptions as an exclusion",
        default=True,
    )
    lead_suggestion_reuse_days = fields.Integer(
        string="Reuse the suggestion if the data does not change (days)",
        default=30,
        help="0 means never reuse.",
    )
    lead_suggestion_allow_regenerate = fields.Boolean(
        string="Allow generating again with the same data",
        default=False,
    )
    lead_suggestion_default_reply_lang = fields.Selection(
        [("es", "Spanish"), ("en", "English")],
        string="Language of the draft if the customer speaks neither Spanish nor "
        "English",
        default="es",
        required=True,
    )
    # R125: a legal choice, without default.
    lead_suggestion_disclosure = fields.Selection(
        [
            ("none", "Do not add a notice"),
            ("footer", "Add a notice at the end of the draft"),
        ],
        string="Notice on draft replies",
        help="Choose according to your legal adviser's criteria. The application "
        "does not decide for you, and keeps who chose and when.",
    )
    lead_suggestion_disclosure_text = fields.Char(
        string="Notice text",
        translate=True,
    )
    lead_suggestion_retention_days = fields.Integer(
        string="Keep suggestions (days)",
        default=180,
    )

    # -- defaults ----------------------------------------------------------------

    def _lead_suggestion_default_disclosure(self, lang):
        """R125: the default notice in ``lang`` (our words)."""
        return (
            self.with_context(lang=lang)
            .env._(
                "This message was prepared with the help of an automated system "
                "and reviewed by a person before sending."
            )
            .strip()
        )

    def _lead_suggestion_set_defaults(self):
        """R120, R125: default fields to send and the default notice text, in
        every installed language."""
        default_fields = self._default_lead_suggestion_fields()
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for company in self.sudo():
            if not company.lead_suggestion_field_ids:
                company.lead_suggestion_field_ids = [fields.Command.set(default_fields)]
            if company.with_context(lang="en_US").lead_suggestion_disclosure_text:
                continue
            company.with_context(
                lang="en_US"
            ).lead_suggestion_disclosure_text = (
                self._lead_suggestion_default_disclosure("en_US")
            )
            translations = {
                lang: self._lead_suggestion_default_disclosure(lang)
                for lang in langs
                if lang != "en_US"
            }
            if translations:
                company.update_field_translations(
                    "lead_suggestion_disclosure_text", translations
                )

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._lead_suggestion_set_defaults()
        companies._lead_suggestion_force_mask()
        return companies

    def write(self, vals):
        result = super().write(vals)
        if "language_model_personal_data_basis" in vals or (
            "lead_suggestion_mask" in vals
        ):
            self._lead_suggestion_force_mask()
        return result

    def _lead_suggestion_force_mask(self):
        """R120: masking is always on under L1 "dissociated" (R31)."""
        forced = self.filtered(
            lambda c: c.language_model_personal_data_basis == "dissociated"
            and not c.lead_suggestion_mask
        )
        if forced:
            forced.write({"lead_suggestion_mask": True})

    # -- helpers for the feature -------------------------------------------------

    def _lead_suggestion_masking(self):
        """R114: masking on, always under L1 "dissociated"."""
        self.ensure_one()
        return bool(
            self.lead_suggestion_mask
            or self.language_model_personal_data_basis == "dissociated"
        )

    @api.model
    def _lead_suggestion_lang_code(self, short):
        """An installed language code for ``es`` or ``en``."""
        user_lang = self.env.user.lang or ""
        if user_lang.split("_")[0] == short:
            return user_lang
        installed = [code for code, _name in self.env["res.lang"].get_installed()]
        preferred = {"es": "es_ES", "en": "en_US"}[short]
        if preferred in installed:
            return preferred
        for code in installed:
            if code.split("_")[0] == short:
                return code
        return preferred

    def _lead_suggestion_disclosure_for(self, short):
        """R125, R152: the notice text in the draft's language (``es``/``en``)."""
        self.ensure_one()
        lang = self._lead_suggestion_lang_code(short)
        company = self.sudo().with_context(lang=lang)
        text = (company.lead_suggestion_disclosure_text or "").strip()
        english_default = self._lead_suggestion_default_disclosure("en_US")
        if not text or (short != "en" and text == english_default):
            # No text, or the English default shown for a language that has no
            # translation of it: our default in that language.
            text = self._lead_suggestion_default_disclosure(lang)
        return text

    # -- constraints -------------------------------------------------------------

    @api.constrains(*(name for name, _low, _high in RANGES))
    def _check_lead_suggestion_ranges(self):
        for company in self:
            for name, low, high in RANGES:
                value = company[name]
                if value < low or (high is not None and value > high):
                    label = self._fields[name]._description_string(self.env)
                    if high is None:
                        message = self.env._(
                            "%(field)s must be at least %(low)s.",
                            field=label,
                            low=low,
                        )
                    else:
                        message = self.env._(
                            "%(field)s must be between %(low)s and %(high)s.",
                            field=label,
                            low=low,
                            high=high,
                        )
                    raise ValidationError(message)

    @api.constrains("lead_suggestion_field_ids", "lead_suggestion_personal_field_ids")
    def _check_lead_suggestion_fields(self):
        """R122: only the fields of the spec's table, each in its list."""
        for company in self:
            for field in company.lead_suggestion_field_ids:
                if field.model != "crm.lead" or field.name not in SENDABLE_FIELDS:
                    raise ValidationError(
                        self.env._(
                            "The field %(field)s cannot be sent as opportunity data.",
                            field=field.name,
                        )
                    )
            for field in company.lead_suggestion_personal_field_ids:
                if field.model != "crm.lead" or field.name not in PERSONAL_FIELDS:
                    raise ValidationError(
                        self.env._(
                            "The field %(field)s cannot be sent as contact data.",
                            field=field.name,
                        )
                    )

    @api.constrains(
        "lead_suggestion_enabled",
        "lead_suggestion_provider_id",
        "lead_suggestion_disclosure",
    )
    def _check_lead_suggestion_enabled(self):
        """R121: what turning the suggestions on needs."""
        for company in self:
            problem = company._lead_suggestion_setup_problem()
            if problem:
                raise ValidationError(problem)

    def _lead_suggestion_setup_problem(self):
        """R121: None, or the message of the first missing item."""
        self.ensure_one()
        company = self.sudo()
        provider = company.lead_suggestion_provider_id
        if provider and provider.location == "abroad":
            transfer = company.language_model_transfer_basis
            if not transfer:
                return self.env._(
                    "To use a provider in another country, first choose the basis "
                    "for sending data out of the country (General Settings)."
                )
            if transfer == "none":
                return self.env._(
                    "Your company decided not to send data out of the country."
                )
        if not company.lead_suggestion_enabled:
            return None
        if not company.language_model_enabled:
            return self.env._("First turn on language models in General Settings.")
        if not provider:
            return self.env._("Choose a provider.")
        try:
            provider._check_usable(company)
        except LanguageModelError:
            return self.env._(
                "This provider cannot be used for %(company)s.",
                company=company.name,
            )
        if not company.lead_suggestion_disclosure:
            return self.env._("Choose whether draft replies carry a notice.")
        return None
