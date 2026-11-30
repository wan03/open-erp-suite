# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError


class MailWhatsappDocumentMixin(models.AbstractModel):
    """Header button opening the WhatsApp composer on a document (R16, R60)."""

    _name = "mail.whatsapp.document.mixin"
    _description = "WhatsApp button on documents"

    whatsapp_available = fields.Boolean(compute="_compute_whatsapp_available")

    @api.depends_context("uid", "allowed_company_ids")
    def _compute_whatsapp_available(self):
        available = self.env.user.has_group("mail_gateway.gateway_user") and bool(
            self.env["mail.gateway"]._whatsapp_gateways_for_user()
        )
        for record in self:
            record.whatsapp_available = available

    def action_whatsapp_open_composer(self):
        self.ensure_one()
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(
                self.env._("Only WhatsApp agents can send WhatsApp messages.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send a WhatsApp message"),
            "res_model": "whatsapp.composer",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
            },
        }
