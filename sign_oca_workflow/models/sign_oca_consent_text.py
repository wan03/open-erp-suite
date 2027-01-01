# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import html_escape

from . import shipped_texts
from .evidence_format import sha256_hex
from .internal import internal, is_internal

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
DRAFT_FIELDS = {"title", "body", "lang", "company_id"}


class SignOcaVersionedTextMixin(models.AbstractModel):
    """Versioned texts (R28, R29, R110): draft, then active, then retired."""

    _name = "sign.oca.versioned.text.mixin"
    _description = "Versioned text of the signing workflow"
    _order = "company_id, version desc"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        ondelete="cascade",
        index=True,
    )
    version = fields.Integer(readonly=True, copy=False)
    body = fields.Html(required=True, sanitize_attributes=False)
    state = fields.Selection(
        [("draft", "Draft"), ("active", "In force"), ("retired", "Retired")],
        default="draft",
        required=True,
        readonly=True,
        copy=False,
    )
    activated_on = fields.Datetime(readonly=True, copy=False)
    activated_by = fields.Many2one("res.users", readonly=True, copy=False)

    def _version_domain(self):
        self.ensure_one()
        return [("company_id", "=", self.company_id.id)]

    def _next_version(self, vals):
        domain = [("company_id", "=", vals.get("company_id") or self.env.company.id)]
        domain += self._version_extra_domain(vals)
        last = self.sudo().search(domain, order="version desc", limit=1)
        return (last.version or 0) + 1

    def _version_extra_domain(self, vals):
        return []

    @api.model_create_multi
    def create(self, vals_list):
        records = self.browse()
        # One by one so that two drafts in one call get consecutive versions.
        for vals in vals_list:
            vals = dict(vals, version=self._next_version(vals))
            if not is_internal(self):
                vals["state"] = "draft"
            records |= super().create([vals])
        return records

    def _frozen_error(self):
        return UserError(
            self.env._(
                "A consent text in use or in force cannot be changed; create a new "
                "version."
            )
        )

    def write(self, vals):
        if not is_internal(self) and self.filtered(lambda t: t.state != "draft"):
            raise self._frozen_error()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        if self.filtered(lambda t: t.state != "draft"):
            raise self._frozen_error()

    def action_activate(self):
        """Make the draft the only text in force of its kind."""
        for record in self:
            if record.state != "draft":
                raise UserError(self.env._("Only a draft can be activated."))
            previous = self.search(
                record._version_domain() + [("state", "=", "active")]
            )
            internal(previous).write({"state": "retired"})
            internal(record).write(record._activation_values())
            record._after_activation(previous)
        return True

    def _activation_values(self):
        return {
            "state": "active",
            "activated_on": fields.Datetime.now(),
            "activated_by": self.env.user.id,
        }

    def _after_activation(self, previous):
        return True

    def action_new_version(self):
        self.ensure_one()
        new = self.copy({"state": "draft"})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": new.id,
            "view_mode": "form",
            "target": "current",
        }


class SignOcaConsentText(models.Model):
    """R28-R32: the text each signer accepts before signing."""

    _name = "sign.oca.consent.text"
    _inherit = "sign.oca.versioned.text.mixin"
    _description = "Consent text for electronic signing"
    _order = "company_id, lang, version desc"

    lang = fields.Char(
        string="Language",
        required=True,
        default="es_DO",
        help="Code of the language (for example es_DO).",
    )
    title = fields.Char(default=lambda self: shipped_texts.CONSENT_TITLE)
    body_sha256 = fields.Char(string="Body SHA-256", readonly=True, copy=False)

    def _version_domain(self):
        self.ensure_one()
        return super()._version_domain() + [("lang", "=", self.lang)]

    def _version_extra_domain(self, vals):
        return [("lang", "=", vals.get("lang") or "es_DO")]

    @api.constrains("lang")
    def _check_lang(self):
        Lang = self.env["res.lang"].with_context(active_test=False)
        for text in self:
            if not Lang.search_count([("code", "=", text.lang)]):
                raise ValidationError(
                    self.env._("%(code)s is not a language code.", code=text.lang)
                )

    def _activation_values(self):
        values = super()._activation_values()
        values["body_sha256"] = sha256_hex((self.body or "").encode("utf-8"))
        return values

    @api.model
    def _sign_workflow_create_shipped(self, company):
        """R30: the Spanish draft of R36, version 1, never activated by us."""
        return self.sudo().create(
            {
                "company_id": company.id,
                "lang": "es_DO",
                "title": shipped_texts.CONSENT_TITLE,
                "body": shipped_texts.CONSENT_BODY,
            }
        )

    @api.model
    def _sign_workflow_active_for(self, company, lang=None):
        """R31: the active text in `lang`, else the active Spanish text."""
        Text = self.sudo()
        base = [("company_id", "=", company.id), ("state", "=", "active")]
        if lang:
            text = Text.search(base + [("lang", "=", lang)], limit=1)
            if text:
                return text
        return Text.search(base + [("lang", "=like", "es%")], limit=1)

    def _sign_workflow_values(self, signer):
        """R32: the plain-text values of the placeholders, in the text's language."""
        signer = signer.with_context(lang=self.lang or signer.env.lang)
        request = signer.request_id
        company = request.company_id
        return {
            "empresa": company.name or "",
            "correo_empresa": company.email or "",
            "direccion_empresa": company._sign_workflow_address(),
            "firmante": signer.partner_id.name or "",
            "documento": request.name or "",
            "referencia": request.workflow_ref or "",
            "conservacion": request._sign_workflow_retention_sentence(),
            "datos_tecnicos": request._sign_workflow_technical_data_sentence(),
        }

    def _sign_workflow_render(self, signer):
        """R32: the body with the placeholders replaced by escaped plain text."""
        self.ensure_one()
        values = self._sign_workflow_values(signer)

        def replace(match):
            key = match.group(1)
            if key not in values:
                return match.group(0)
            return str(html_escape(values[key]))

        return Markup(PLACEHOLDER.sub(replace, str(self.body or "")))
