# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models

# The switch and the two legal choices are written to the company together, in
# one write, so that the switch and the choice it needs (R30) can be set in the
# same save of the settings.
SWITCH_FIELDS = (
    "language_model_enabled",
    "language_model_personal_data_basis",
    "language_model_transfer_basis",
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    language_model_enabled = fields.Boolean(
        string="Allow the use of language models",
        compute="_compute_language_model_switch",
        inverse="_inverse_language_model_switch",
        readonly=False,
    )
    language_model_personal_data_basis = fields.Selection(
        selection=lambda self: self.env["res.company"]
        ._fields["language_model_personal_data_basis"]
        ._description_selection(self.env),
        string="Basis for sending personal data to the model",
        compute="_compute_language_model_switch",
        inverse="_inverse_language_model_switch",
        readonly=False,
    )
    language_model_transfer_basis = fields.Selection(
        selection=lambda self: self.env["res.company"]
        ._fields["language_model_transfer_basis"]
        ._description_selection(self.env),
        string="Sending data to services in another country",
        compute="_compute_language_model_switch",
        inverse="_inverse_language_model_switch",
        readonly=False,
    )
    language_model_personal_data_basis_chosen = fields.Char(
        compute="_compute_language_model_chosen"
    )
    language_model_transfer_basis_chosen = fields.Char(
        compute="_compute_language_model_chosen"
    )
    language_model_monthly_requests = fields.Integer(
        related="company_id.language_model_monthly_requests", readonly=False
    )
    language_model_user_monthly_requests = fields.Integer(
        related="company_id.language_model_user_monthly_requests", readonly=False
    )
    language_model_monthly_cost = fields.Monetary(
        related="company_id.language_model_monthly_cost",
        currency_field="language_model_currency_id",
        readonly=False,
    )
    language_model_currency_id = fields.Many2one(
        related="company_id.currency_id", string="Company currency"
    )
    language_model_log_retention_days = fields.Integer(
        related="company_id.language_model_log_retention_days", readonly=False
    )

    @api.depends("company_id")
    def _compute_language_model_switch(self):
        for settings in self:
            company = settings.company_id
            for name in SWITCH_FIELDS:
                settings[name] = company[name]

    def _inverse_language_model_switch(self):
        for settings in self:
            values = {
                name: settings[name]
                for name in SWITCH_FIELDS
                if settings[name] != settings.company_id[name]
            }
            if values:
                settings.company_id.write(values)

    @api.depends("company_id")
    def _compute_language_model_chosen(self):
        Choice = self.env["language.model.legal.choice"]
        for settings in self:
            for code in (
                "language_model_personal_data_basis",
                "language_model_transfer_basis",
            ):
                settings[f"{code}_chosen"] = Choice._chosen_text(
                    settings.company_id, code
                )
