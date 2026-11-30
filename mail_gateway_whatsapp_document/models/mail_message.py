# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

# Notification fields that the document notification mirrors from the
# conversation notification, which is the one sent to Meta.
MIRRORED_FIELDS = (
    "whatsapp_error_code",
    "whatsapp_failure_class",
    "whatsapp_retry_count",
    "whatsapp_next_retry_date",
    "whatsapp_request",
    "whatsapp_template_id",
)


class MailMessage(models.Model):
    _inherit = "mail.message"

    whatsapp_wamid = fields.Char(
        string="WhatsApp message ID", index=True, readonly=True
    )

    def _send_to_gateway_thread(self, gateway_channel_id):
        result = super()._send_to_gateway_thread(gateway_channel_id)
        gateway = gateway_channel_id.sudo().gateway_id
        if gateway.gateway_type != "whatsapp":
            return result
        message = self.sudo()
        channel = (
            self.env["discuss.channel"]
            .sudo()
            .search(
                [
                    ("gateway_id", "=", gateway.id),
                    ("gateway_channel_token", "=", gateway_channel_id.gateway_token),
                ],
                limit=1,
            )
        )
        if not channel:
            return result
        if message.model and message.model != "discuss.channel" and message.res_id:
            record = self.env[message.model].browse(message.res_id)
            channel._whatsapp_set_document(record)
        channel_message = message.gateway_message_ids.filtered(
            lambda m: m.model == "discuss.channel" and m.res_id == channel.id
        )[-1:]
        sent = channel_message.notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
            and n.gateway_channel_id == channel
        )[:1]
        copies = message.notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
            and n.gateway_channel_id == channel
        )
        if sent and copies:
            values = {name: sent[name] for name in MIRRORED_FIELDS}
            values["whatsapp_template_id"] = sent.whatsapp_template_id.id
            values["failure_reason"] = sent.failure_reason
            copies.write(values)
        return result
