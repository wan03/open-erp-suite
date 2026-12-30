# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

from .mail_gateway_whatsapp import QUEUE_KEY


class MailMessage(models.Model):
    _inherit = "mail.message"

    def _send_to_gateway_thread(self, gateway_channel_id):
        """R83: a message posted by a WhatsApp step leaves its document
        notification ``ready`` and queued, like its conversation notification
        (OCA marks it sent)."""
        result = super()._send_to_gateway_thread(gateway_channel_id)
        if not self.env.context.get(QUEUE_KEY):
            return result
        message = self.sudo()
        queued = message.gateway_message_ids.notification_ids.filtered(
            lambda n: n.notification_type == "gateway" and n.whatsapp_queued_date
        )
        for notification in queued:
            message.notification_ids.filtered(
                lambda n, channel=notification.gateway_channel_id: (
                    n.notification_type == "gateway" and n.gateway_channel_id == channel
                )
            ).write(
                {
                    "notification_status": "ready",
                    "whatsapp_queued_date": notification.whatsapp_queued_date,
                }
            )
        return result
