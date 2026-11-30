# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.mail.tools.discuss import Store

from ..tools import errors

_logger = logging.getLogger(__name__)


class MailNotification(models.Model):
    _inherit = "mail.notification"

    # R58
    gateway_message_id = fields.Char(index=True)
    whatsapp_error_code = fields.Integer(readonly=True)
    whatsapp_failure_class = fields.Selection(
        [
            (errors.CONFIGURATION, "Configuration"),
            (errors.TEMPORARY, "Temporary"),
            (errors.WINDOW, "Service window"),
            (errors.CONSENT, "Consent"),
            (errors.PERMANENT, "Permanent"),
            (errors.TEMPLATE, "Template"),
        ],
        readonly=True,
    )
    whatsapp_retry_count = fields.Integer(readonly=True)
    whatsapp_next_retry_date = fields.Datetime(readonly=True, index=True)
    whatsapp_request = fields.Json(
        readonly=True, help="Body of the last request sent to Meta, without token."
    )
    whatsapp_template_id = fields.Many2one(
        "mail.whatsapp.template", readonly=True, ondelete="set null"
    )
    whatsapp_can_retry = fields.Boolean(compute="_compute_whatsapp_can_retry")

    @api.depends(
        "notification_status", "gateway_type", "whatsapp_failure_class"
    )
    def _compute_whatsapp_can_retry(self):
        for notification in self:
            notification.whatsapp_can_retry = (
                notification.notification_type == "gateway"
                and notification.gateway_type == "whatsapp"
                and notification.notification_status == "exception"
                and notification.whatsapp_failure_class
                not in (errors.CONSENT, errors.WINDOW)
            )

    def _to_store_defaults(self, target):
        return super()._to_store_defaults(target) + [
            Store.Attr(
                "whatsapp_can_retry",
                predicate=lambda n: n.notification_type == "gateway",
            ),
        ]

    # ------------------------------------------------------------------
    # Both notifications of a message (document and conversation)
    # ------------------------------------------------------------------
    def _whatsapp_siblings(self):
        """The notification itself and its twin: the conversation notification
        of a document notification, or the reverse."""
        result = self.sudo()
        for notification in self.sudo():
            message = notification.mail_message_id
            channel = notification.gateway_channel_id
            if message.model == "discuss.channel":
                twins = message.gateway_message_id.notification_ids
            else:
                twins = message.gateway_message_ids.notification_ids
            result |= twins.filtered(
                lambda n, channel=channel: n.notification_type == "gateway"
                and n.gateway_channel_id == channel
            )
        return result

    def _whatsapp_sending(self):
        """The conversation notification, the one that is sent to Meta."""
        return self._whatsapp_siblings().filtered(
            lambda n: n.mail_message_id.model == "discuss.channel"
        )

    # ------------------------------------------------------------------
    # Retries (R55-R57)
    # ------------------------------------------------------------------
    @api.model
    def _cron_whatsapp_retry(self):
        notifications = self.sudo().search(
            [
                ("notification_type", "=", "gateway"),
                ("gateway_type", "=", "whatsapp"),
                ("notification_status", "=", "exception"),
                ("whatsapp_next_retry_date", "!=", False),
                ("whatsapp_next_retry_date", "<=", fields.Datetime.now()),
                ("mail_message_id.model", "=", "discuss.channel"),
            ]
        )
        for notification in notifications:
            try:
                with self.env.cr.savepoint():
                    notification._whatsapp_retry()
            except Exception:
                _logger.exception(
                    "WhatsApp retry of notification %s failed", notification.id
                )
                self.env.invalidate_all()

    def _whatsapp_retry(self):
        for notification in self.sudo():
            gateway = notification.gateway_channel_id.gateway_id
            self.env["mail.gateway.whatsapp"]._whatsapp_deliver(
                gateway, notification, notification.whatsapp_template_id, retry=True
            )
            notification.mail_message_id._notify_message_notification_update()

    def action_whatsapp_retry(self):
        """R57: retry a failed message by hand."""
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(self.env._("Only WhatsApp agents can retry messages."))
        for notification in self:
            if not notification.sudo().whatsapp_can_retry:
                raise UserError(self.env._("This message cannot be sent again."))
            notification.mail_message_id.check_access("read")
            sending = notification._whatsapp_sending()
            sending.write({"whatsapp_retry_count": 0})
            sending._whatsapp_retry()
        return True
