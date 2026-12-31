# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

LEGAL_HELP = (
    "Choose according to your legal adviser's criteria. The application does not "
    "decide for you, and keeps who chose and when."
)


class ResCompany(models.Model):
    _inherit = "res.company"

    # R30
    language_model_enabled = fields.Boolean(
        string="Allow the use of language models",
        default=False,
    )
    # R31, L1 and L2: no default, the business chooses.
    language_model_personal_data_basis = fields.Selection(
        [
            ("relationship", "Commercial or contractual relationship with the contact"),
            ("consent", "Consent recorded for the contact"),
            ("dissociated", "Dissociated (masked) data only"),
        ],
        string="Basis for sending personal data to the model",
        help=LEGAL_HELP,
    )
    language_model_transfer_basis = fields.Selection(
        [
            (
                "precontractual",
                "Needed for pre-contractual measures or for the contract",
            ),
            ("consent", "Only with the contact's recorded authorisation"),
            ("none", "Do not send data out of the country"),
        ],
        string="Sending data to services in another country",
        help=LEGAL_HELP,
    )
    # R52
    language_model_monthly_requests = fields.Integer(
        string="Requests per month (company)",
        default=500,
        help="0 means no limit.",
    )
    language_model_user_monthly_requests = fields.Integer(
        string="Requests per month per user",
        default=100,
        help="0 means no limit.",
    )
    language_model_monthly_cost = fields.Monetary(
        string="Maximum spending per month",
        currency_field="currency_id",
        default=0.0,
        help="In the company's currency. 0 means no limit.",
    )
    # R56
    language_model_log_retention_days = fields.Integer(
        string="Keep the request log (days)",
        default=400,
    )

    @api.constrains("language_model_enabled", "language_model_personal_data_basis")
    def _check_language_model_enabled(self):
        """R30: the switch needs the personal-data choice."""
        for company in self:
            if (
                company.language_model_enabled
                and not company.language_model_personal_data_basis
            ):
                raise ValidationError(
                    self.env._(
                        "Before turning language models on, choose the basis for "
                        "sending personal data."
                    )
                )

    @api.constrains(
        "language_model_monthly_requests",
        "language_model_user_monthly_requests",
        "language_model_monthly_cost",
        "language_model_log_retention_days",
    )
    def _check_language_model_limits(self):
        for company in self:
            if (
                company.language_model_monthly_requests < 0
                or company.language_model_user_monthly_requests < 0
                or company.language_model_monthly_cost < 0
            ):
                raise ValidationError(self.env._("Monthly limits cannot be negative."))
            if company.language_model_log_retention_days < 30:
                raise ValidationError(
                    self.env._("The request log must be kept at least 30 days.")
                )

    # -- R32: every change of a legal choice is kept ---------------------------

    def _language_model_legal_fields(self):
        Choice = self.env["language.model.legal.choice"]
        return {
            code: field_name
            for code, (field_name, _sources) in Choice._registered_settings().items()
            if field_name in self._fields
        }

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        legal = self._language_model_legal_fields()
        Choice = self.env["language.model.legal.choice"]
        for company, vals in zip(companies, vals_list, strict=True):
            for code, field_name in legal.items():
                if vals.get(field_name):
                    Choice._record(company, code)
        return companies

    def write(self, vals):
        legal = {
            code: field_name
            for code, field_name in self._language_model_legal_fields().items()
            if field_name in vals
        }
        if not legal:
            return super().write(vals)
        before = {
            (company.id, field_name): company[field_name]
            for company in self
            for field_name in legal.values()
        }
        result = super().write(vals)
        Choice = self.env["language.model.legal.choice"]
        for company in self:
            for code, field_name in legal.items():
                if company[field_name] != before[(company.id, field_name)]:
                    Choice._record(company, code)
        return result

    # -- R35: one check for features -------------------------------------------

    def _language_model_partner_block(self, partner, provider):
        """R35: False, or the reason why ``partner``'s data cannot go to
        ``provider``: ``excluded``, ``no_consent``, ``transfer_not_allowed`` or
        ``transfer_no_consent``. An empty ``partner`` is not excluded and has no
        consent."""
        self.ensure_one()
        company = self.sudo()
        partner = partner.sudo() if partner else partner
        excluded = bool(partner) and partner._language_model_is_excluded()
        consent = bool(partner) and partner._language_model_has_consent()
        if excluded:
            return "excluded"
        if company.language_model_personal_data_basis == "consent" and not consent:
            return "no_consent"
        if provider.sudo().location == "abroad":
            transfer = company.language_model_transfer_basis
            if transfer in (False, "none"):
                return "transfer_not_allowed"
            if transfer == "consent" and not consent:
                return "transfer_no_consent"
        return False
