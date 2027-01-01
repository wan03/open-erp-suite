# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models

CHARGE = "payment.charge.request"
WATCHED = {"gateway_message_id", "notification_status"}


class MailNotification(models.Model):
    _inherit = "mail.notification"

    @api.model_create_multi
    def create(self, vals_list):
        notifications = super().create(vals_list)
        notifications._charge_whatsapp_check_sent()
        return notifications

    def write(self, vals):
        result = super().write(vals)
        if WATCHED & set(vals):
            self._charge_whatsapp_check_sent()
        return result

    def _charge_whatsapp_check_sent(self):
        """R99: a WhatsApp notification of a charge's message that has Meta's
        message id and is not in exception means the message was sent. The
        conversation's notification and the charge's one both lead to the
        charge's message (OCA mail_gateway)."""
        for notification in self.sudo():
            if (
                notification.notification_type != "gateway"
                or notification.gateway_type != "whatsapp"
                or not notification.gateway_message_id
                or notification.notification_status == "exception"
            ):
                continue
            message = notification.mail_message_id
            if message.model != CHARGE:
                message = message.gateway_message_id
            if not message or message.model != CHARGE or not message.res_id:
                continue
            charge = self.env[CHARGE].sudo().browse(message.res_id).exists()
            if charge:
                charge._charge_whatsapp_sent(message)
