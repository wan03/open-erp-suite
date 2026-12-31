# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class MailWhatsappConsent(models.Model):
    _inherit = "mail.whatsapp.consent"

    # R72
    privacy_notice_date = fields.Datetime(
        string="Privacy notice sent", readonly=True, copy=False
    )

    @api.model
    def _whatsapp_block_reason(self, gateway, consent, template):
        """R70: under the basis ``service_relationship``, a utility template
        sent from a WhatsApp ticket, to its conversation, after the customer
        wrote there, needs no recorded opt-in. An opt-out still blocks (R76);
        marketing templates and other documents are unchanged."""
        reason = super()._whatsapp_block_reason(gateway, consent, template)
        if (
            not reason
            or consent.state == "opt_out"
            or template.category != "utility"
            or gateway.whatsapp_update_consent_basis != "service_relationship"
            or not gateway._whatsapp_legal_ready()
        ):
            return reason
        ticket_id = self.env.context.get("whatsapp_ticket_id")
        channel_id = self.env.context.get("whatsapp_ticket_channel_id")
        if not ticket_id or not channel_id:
            return reason
        ticket = self.env["helpdesk.ticket"].sudo().browse(ticket_id).exists()
        channel = self.env["discuss.channel"].sudo().browse(channel_id)
        if ticket and ticket._whatsapp_customer_wrote(channel):
            return False
        return reason
