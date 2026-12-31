# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models
from odoo.exceptions import AccessError


class ResPartner(models.Model):
    _inherit = "res.partner"

    # R33
    language_model_excluded = fields.Boolean(
        string="Exclude from processing with language models",
        default=False,
        groups="base.group_user",
        tracking=True,
        help="The data of this contact, and of the contacts of its company, is "
        "never sent to a language model.",
    )
    # R34
    language_model_consent_date = fields.Datetime(
        string="Consent for language models",
        readonly=True,
        copy=False,
        groups="base.group_user",
    )
    language_model_consent_user_id = fields.Many2one(
        "res.users",
        string="Consent recorded by",
        readonly=True,
        copy=False,
        groups="base.group_user",
    )

    def _language_model_is_excluded(self):
        """R33: the flag on the contact or on its commercial partner."""
        self.ensure_one()
        partner = self.sudo()
        return bool(
            partner.language_model_excluded
            or partner.commercial_partner_id.language_model_excluded
        )

    def _language_model_has_consent(self):
        """R34: consent on the contact itself, and not excluded."""
        self.ensure_one()
        partner = self.sudo()
        return bool(partner.language_model_consent_date) and not (
            partner._language_model_is_excluded()
        )

    def _check_language_model_consent_rights(self):
        if not self.env.user.has_group("base.group_partner_manager"):
            raise AccessError(
                self.env._("Only users who can edit contacts can record consent.")
            )

    def action_language_model_consent_register(self):
        """R34: "Record consent"."""
        self._check_language_model_consent_rights()
        user = self.env.user
        for partner in self:
            partner.write(
                {
                    "language_model_consent_date": fields.Datetime.now(),
                    "language_model_consent_user_id": user.id,
                }
            )
            partner.message_post(
                body=self.env._(
                    "Consent for language models recorded by %(user)s.",
                    user=user.name,
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_language_model_consent_withdraw(self):
        """R34: "Withdraw consent"."""
        self._check_language_model_consent_rights()
        user = self.env.user
        for partner in self:
            partner.write(
                {
                    "language_model_consent_date": False,
                    "language_model_consent_user_id": False,
                }
            )
            partner.message_post(
                body=self.env._(
                    "Consent for language models withdrawn by %(user)s.",
                    user=user.name,
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True
