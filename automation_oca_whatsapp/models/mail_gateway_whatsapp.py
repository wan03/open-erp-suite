# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from odoo.addons.mail_gateway_whatsapp_document.models.mail_gateway_whatsapp import (
    _timestamp,
)

# Context key of a WhatsApp step's post (R83): the gateway notifications are
# left ``ready`` and queued for the send job instead of being sent.
QUEUE_KEY = "automation_whatsapp_queue"


class MailGatewayWhatsappService(models.AbstractModel):
    _inherit = "mail.gateway.whatsapp"

    # ------------------------------------------------------------
    # Posting without sending (R83, R87)
    # ------------------------------------------------------------

    def _send(
        self,
        gateway,
        record,
        auto_commit=False,
        raise_exception=False,
        parse_mode=False,
    ):
        if not self.env.context.get(QUEUE_KEY):
            return super()._send(
                gateway,
                record,
                auto_commit=auto_commit,
                raise_exception=raise_exception,
                parse_mode=parse_mode,
            )
        for notification in record.sudo():
            notification.write(
                {
                    "notification_status": "ready",
                    "failure_type": False,
                    "failure_reason": False,
                    "whatsapp_queued_date": fields.Datetime.now(),
                    "whatsapp_template_id": self._whatsapp_template_of(notification).id
                    or False,
                }
            )
        return None

    def _whatsapp_deliver(
        self, gateway, notification, template, retry=False, raise_exception=False
    ):
        """R88: the traces follow each delivery attempt, the send job's and
        WA's retries."""
        result = super()._whatsapp_deliver(
            gateway,
            notification,
            template,
            retry=retry,
            raise_exception=raise_exception,
        )
        notification.sudo()._automation_whatsapp_sync_traces()
        return result

    # ------------------------------------------------------------
    # Statuses and replies (R90, R91)
    # ------------------------------------------------------------

    def _whatsapp_receive_status(self, gateway, info):
        result = super()._whatsapp_receive_status(gateway, info)
        status = info.get("status") if isinstance(info, dict) else None
        wamid = info.get("id") if isinstance(info, dict) else None
        if status not in ("delivered", "read", "failed") or not wamid:
            return result
        notifications = (
            self.env["mail.notification"]
            .sudo()
            .search(
                [
                    ("notification_type", "=", "gateway"),
                    ("gateway_message_id", "=", wamid),
                    ("gateway_channel_id.gateway_id", "=", gateway.id),
                ]
            )
        )
        traces = notifications._automation_whatsapp_traces()
        if not traces:
            return result
        if status == "delivered":
            traces._whatsapp_set_delivered()
        elif status == "read":
            traces._whatsapp_set_read(_timestamp(info.get("timestamp")))
        else:
            sending = (
                notifications.filtered(
                    lambda n: n.mail_message_id.model == "discuss.channel"
                )[:1]
                or notifications[:1]
            )
            traces._whatsapp_set_failed(
                sending.whatsapp_error_code, sending.failure_reason
            )
        return result

    def _whatsapp_receive_message(self, gateway, message, contacts):
        wamid = message.get("id") if isinstance(message, dict) else None
        duplicate = bool(wamid) and self._whatsapp_is_duplicate(gateway, wamid)
        result = super()._whatsapp_receive_message(gateway, message, contacts)
        if duplicate or not wamid:
            return result
        incoming = (
            self.env["mail.message"]
            .sudo()
            .search(
                [("whatsapp_wamid", "=", wamid), ("model", "=", "discuss.channel")],
                order="id desc",
            )
        )
        channels = (
            self.env["discuss.channel"]
            .sudo()
            .browse(incoming.mapped("res_id"))
            .filtered(lambda c: c.gateway_id == gateway)
        )
        incoming = incoming.filtered(lambda m: m.res_id in channels.ids)[:1]
        if not incoming:
            return result
        quoted = (message.get("context") or {}).get("id")
        self.env["mailing.trace"]._whatsapp_register_reply(
            channels.browse(incoming.res_id), incoming.date, quoted
        )
        return result
