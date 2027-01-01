# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from . import legal

LEGAL_FIELDS = {
    "sign_workflow_agreement_basis": "agreement_basis",
    "sign_workflow_technical_data": "technical_data",
    "sign_workflow_certificate_party_data": "certificate_party_data",
    "sign_workflow_retention": "retention",
}


class ResCompany(models.Model):
    _inherit = "res.company"

    # L1-L4 (R106): no default, chosen by a sign administrator.
    sign_workflow_agreement_basis = fields.Selection(
        legal.AGREEMENT_BASIS,
        string="Agreement of the parties to sign electronically",
    )
    sign_workflow_technical_data = fields.Selection(
        legal.TECHNICAL_DATA,
        string="Technical data of the signer that are kept",
    )
    sign_workflow_certificate_party_data = fields.Selection(
        legal.CERTIFICATE_PARTY_DATA,
        string="Data of the other signers in the certificate signers receive",
    )
    sign_workflow_retention = fields.Selection(
        legal.RETENTION,
        string="Minimum retention period",
    )
    sign_workflow_retention_years = fields.Integer(string="Years")
    sign_workflow_retention_rule = fields.Char(string="Rule that sets the period")
    # Company defaults (R145): ordinary settings, no history.
    sign_workflow_validity_days = fields.Integer(
        string="Signature request validity (days)",
        default=30,
        help="Days from creation to the default expiry date of a request; 0 means "
        "no expiry.",
    )
    sign_workflow_reminder_interval = fields.Integer(
        string="Remind every (days)", default=3
    )
    sign_workflow_reminder_limit = fields.Integer(
        string="Maximum number of reminders", default=3
    )
    sign_workflow_otp_channel = fields.Selection(
        selection="_sign_workflow_channel_selection",
        string="Default verification code",
        default="email",
    )
    sign_workflow_stamp_pages = fields.Boolean(string="Stamp the pages", default=True)
    sign_workflow_download_days = fields.Integer(
        string="Download days after completion", default=30
    )
    sign_workflow_statement_id = fields.Many2one(
        "sign.oca.certificate.statement",
        string="Certificate statement",
        compute="_compute_sign_workflow_statement_id",
    )
    # R91: sign_oca's flag, on by default for the completion e-mail of R91.
    sign_oca_send_sign_request_copy = fields.Boolean(default=True)

    @api.model
    def _sign_workflow_channel_selection(self):
        return self.env["sign.oca.request.signer"]._sign_workflow_channels()

    def _compute_sign_workflow_statement_id(self):
        Statement = self.env["sign.oca.certificate.statement"].sudo()
        for company in self:
            company.sign_workflow_statement_id = Statement.search(
                [("company_id", "=", company.id), ("state", "=", "active")], limit=1
            )

    @api.constrains(
        "sign_workflow_retention",
        "sign_workflow_retention_years",
        "sign_workflow_retention_rule",
    )
    def _check_sign_workflow_retention(self):
        for company in self:
            if company.sign_workflow_retention != "custom":
                continue
            if (
                company.sign_workflow_retention_years < 1
                or not company.sign_workflow_retention_rule
            ):
                raise ValidationError(
                    self.env._(
                        "With another retention period, enter the years (1 or more) "
                        "and the rule that sets it."
                    )
                )

    # Creation and changes -----------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies.sudo()._sign_workflow_install_texts()
        return companies

    def _sign_workflow_install_texts(self):
        """R30, R110: a draft Spanish consent text and an active statement."""
        Text = self.env["sign.oca.consent.text"].sudo()
        Statement = self.env["sign.oca.certificate.statement"].sudo()
        for company in self:
            if not Text.search_count([("company_id", "=", company.id)]):
                Text._sign_workflow_create_shipped(company)
            if not Statement.search_count([("company_id", "=", company.id)]):
                Statement._sign_workflow_create_shipped(company)

    def write(self, vals):
        legal_keys = [k for k in vals if k in LEGAL_FIELDS] + [
            k
            for k in ("sign_workflow_retention_years", "sign_workflow_retention_rule")
            if k in vals
        ]
        if not legal_keys:
            return super().write(vals)
        changed = any(
            company[key] != vals[key] for company in self for key in legal_keys
        )
        if (
            changed
            and not self.env.su
            and not self.env.user.has_group("sign_oca.sign_oca_group_admin")
        ):
            raise AccessError(
                self.env._("Only sign administrators can change the legal choices.")
            )
        before = {company: company._sign_workflow_legal_values() for company in self}
        result = super().write(vals)
        for company in self:
            company._sign_workflow_record_decisions(before[company])
        return result

    def _sign_workflow_legal_values(self):
        self.ensure_one()
        return {
            setting: self._sign_workflow_legal_value_text(setting)
            for setting in LEGAL_FIELDS.values()
        }

    def _sign_workflow_legal_value_text(self, setting):
        """The stored value, written as a decision shows it."""
        field_name = legal.SETTINGS[setting][0]
        value = self[field_name]
        if setting == "retention" and value == "custom":
            return self.env._(
                "%(value)s (%(years)s years, «%(rule)s»)",
                value=value,
                years=self.sign_workflow_retention_years,
                rule=self.sign_workflow_retention_rule or "",
            )
        return value or ""

    def _sign_workflow_record_decisions(self, before):
        """R107: one decision per changed legal choice."""
        Decision = self.env["sign.oca.workflow.legal.decision"].sudo()
        note = self.env.context.get("sign_workflow_decision_note") or False
        for setting, old_value in before.items():
            new_value = self._sign_workflow_legal_value_text(setting)
            if new_value == old_value:
                continue
            field_name = legal.SETTINGS[setting][0]
            option = self[field_name]
            source = legal.sources(self.env)[setting].get(option) if option else ""
            Decision.create(
                {
                    "company_id": self.id,
                    "setting": setting,
                    "old_value": old_value,
                    "new_value": new_value,
                    "source_text": str(source) if source else False,
                    "user_id": self.env.user.id,
                    "note": note,
                }
            )

    # Helpers -------------------------------------------------------------------
    def _sign_workflow_retention_years(self):
        """R106 L4: the years of the retention choice, 0 when not chosen."""
        self.ensure_one()
        if self.sign_workflow_retention == "10":
            return 10
        if self.sign_workflow_retention == "custom":
            return self.sign_workflow_retention_years
        return 0

    def _sign_workflow_legal_ready(self):
        self.ensure_one()
        return all(self[name] for name in LEGAL_FIELDS)

    def _sign_workflow_tz(self, user=None):
        """R5: the company partner's tz, else the responsible's, else UTC."""
        self.ensure_one()
        name = self.partner_id.tz or (user and user.tz) or "UTC"
        try:
            return pytz.timezone(name)
        except pytz.UnknownTimeZoneError:
            return pytz.UTC

    def _sign_workflow_today(self, user=None):
        """Today in the company's time zone (R5)."""
        self.ensure_one()
        tz = self._sign_workflow_tz(user or self.env.user)
        return datetime.now(pytz.UTC).astimezone(tz).date()

    def _sign_workflow_lang(self):
        """R146: the Spanish language used for signers (pages, e-mails, reports).

        The company partner's language when it is Spanish and active, else an
        active Spanish language (Dominican Spanish first), else Spanish of the
        Dominican Republic, whose code translations load from es.po anyway.
        """
        self.ensure_one()
        langs = self.env["res.lang"].get_installed()
        codes = [code for code, _name in langs]
        own = self.partner_id.lang
        if own and own.startswith("es") and own in codes:
            return own
        if "es_DO" in codes:
            return "es_DO"
        spanish = [code for code in codes if code.startswith("es")]
        return spanish[0] if spanish else "es_DO"

    def _sign_workflow_address(self):
        """R32: street, city, country on one line."""
        self.ensure_one()
        parts = [self.street, self.street2, self.city, self.country_id.name]
        return ", ".join(p for p in parts if p)
