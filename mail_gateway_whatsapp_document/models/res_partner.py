# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "mail.whatsapp.document.mixin"]

    whatsapp_consent_count = fields.Integer(compute="_compute_whatsapp_consent_count")

    @api.depends("phone_sanitized")
    @api.depends_context("allowed_company_ids")
    def _compute_whatsapp_consent_count(self):
        Consent = self.env["mail.whatsapp.consent"]
        if not Consent.has_access("read"):
            self.whatsapp_consent_count = 0
            return
        for partner in self:
            partner.whatsapp_consent_count = (
                Consent.search_count(
                    [
                        ("phone_sanitized", "=", partner.phone_sanitized),
                        ("company_id", "in", self.env.companies.ids + [False]),
                    ]
                )
                if partner.phone_sanitized
                else 0
            )

    def action_view_whatsapp_consents(self):
        """R39: the WhatsApp consents of the contact's number."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "mail_gateway_whatsapp_document.mail_whatsapp_consent_action"
        )
        action["domain"] = [("phone_sanitized", "=", self.phone_sanitized)]
        action["context"] = {"default_phone_sanitized": self.phone_sanitized}
        return action
