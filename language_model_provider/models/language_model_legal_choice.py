# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""History of the legal choices (spec crm_lead_suggestion R31, R32)."""

from odoo import api, fields, models
from odoo.tools.misc import format_date


class LanguageModelLegalChoice(models.Model):
    _name = "language.model.legal.choice"
    _description = "Language model legal choice"
    _order = "date desc, id desc"
    _rec_name = "setting_label"

    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True
    )
    setting = fields.Char(string="Setting code", required=True, readonly=True)
    setting_label = fields.Char(string="Setting", translate=True, readonly=True)
    value = fields.Char(readonly=True)
    value_label = fields.Char(string="Choice", translate=True, readonly=True)
    source = fields.Char(translate=True, readonly=True)
    user_id = fields.Many2one("res.users", string="Chosen by", readonly=True)
    date = fields.Datetime(required=True, readonly=True)

    @api.model
    def _registered_settings(self):
        """R31, R32: ``{code: (company field, {value: source text})}``.

        Extension point: modules add their legal choices (R125) and call
        ``super()``. Source texts are translated in the environment's language
        (``self.env._``), so that the history keeps them in every language.
        """
        return {
            "language_model_personal_data_basis": (
                "language_model_personal_data_basis",
                {
                    "relationship": self.env._("Ley 172-13, art. 27, numeral 4"),
                    "consent": self.env._("Ley 172-13, art. 5, numeral 4, and art. 27"),
                    "dissociated": self.env._("Ley 172-13, art. 27, numeral 9"),
                },
            ),
            "language_model_transfer_basis": (
                "language_model_transfer_basis",
                {
                    "precontractual": self.env._("Ley 172-13, art. 80, numeral 6"),
                    "consent": self.env._("Ley 172-13, art. 80, numeral 1"),
                    "none": self.env._("Decision of the business"),
                },
            ),
        }

    @api.model
    def _texts_by_lang(self, code, value):
        """{lang: (setting label, value label, source)} for the installed
        languages."""
        field_name, _sources = self._registered_settings()[code]
        field = self.env["res.company"]._fields[field_name]
        texts = {}
        for lang, _name in self.env["res.lang"].get_installed():
            in_lang = self.with_context(lang=lang)
            env = in_lang.env
            labels = dict(field._description_selection(env))
            sources = in_lang._registered_settings()[code][1]
            source_text = (sources.get(value) or "") if value else ""
            texts[lang] = (
                field._description_string(env),
                labels.get(value, "") if value else "",
                source_text,
            )
        return texts

    @api.model
    def _record(self, company, code):
        """R32: keep the current value of setting ``code`` of ``company``, with
        the user and the time."""
        field_name, _sources = self._registered_settings()[code]
        value = company[field_name] or ""
        texts = self._texts_by_lang(code, value)
        english = texts.get("en_US") or next(iter(texts.values()))
        choice = (
            self.sudo()
            .with_context(lang="en_US")
            .create(
                {
                    "company_id": company.id,
                    "setting": code,
                    "setting_label": english[0],
                    "value": value,
                    "value_label": english[1],
                    "source": english[2],
                    "user_id": self.env.user.id,
                    "date": fields.Datetime.now(),
                }
            )
        )
        for position, field in enumerate(("setting_label", "value_label", "source")):
            translations = {
                lang: text[position]
                for lang, text in texts.items()
                if lang != "en_US" and text[position]
            }
            if translations and choice[field]:
                choice.update_field_translations(field, translations)
        return choice

    @api.model
    def _chosen_text(self, company, code):
        """R32: "Chosen by <user> on <date>" for the latest change, or False."""
        latest = self.sudo().search(
            [("company_id", "=", company.id), ("setting", "=", code)],
            limit=1,
        )
        if not latest:
            return False
        return self.env._(
            "Chosen by %(user)s on %(date)s",
            user=latest.user_id.name or "",
            date=format_date(self.env, latest.date),
        )
