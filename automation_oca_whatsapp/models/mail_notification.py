# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import time
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, modules

from odoo.addons.mail_gateway_whatsapp_document.models.mail_message import (
    MIRRORED_FIELDS,
)
from odoo.addons.mail_gateway_whatsapp_document.tools import errors

_logger = logging.getLogger(__name__)

SEND_JOB_CRON = "automation_oca_whatsapp.ir_cron_automation_whatsapp_send"
# R88: seconds one call of the send job may spend before it hands over to the
# next call (our design, as phase 1 R52).
SEND_TIME_BUDGET = 50.0
# R89: the two pacing windows. A message handed exactly this long ago no
# longer counts.
RATE_WINDOW = timedelta(seconds=60)
DAILY_WINDOW = timedelta(hours=24)


class _Pacing:
    """R89: what each gateway handed to Meta recently, read once per call of
    the send job (two grouped reads per gateway) and kept up to date in
    memory as the job hands messages over."""

    def __init__(self, env):
        self.env = env
        self.rate_dates = {}
        self.daily_channels = {}

    def _load(self, gateway, now):
        if gateway.id in self.rate_dates:
            return
        Notification = self.env["mail.notification"].sudo()
        base = [
            ("whatsapp_handed_date", "!=", False),
            ("gateway_channel_id.gateway_id", "=", gateway.id),
        ]
        recent = Notification.search_fetch(
            base + [("whatsapp_handed_date", ">", now - RATE_WINDOW)],
            ["whatsapp_handed_date"],
        )
        self.rate_dates[gateway.id] = recent.mapped("whatsapp_handed_date")
        groups = Notification._read_group(
            base
            + [
                ("whatsapp_handed_date", ">", now - DAILY_WINDOW),
                ("whatsapp_window_closed", "=", True),
            ],
            ["gateway_channel_id"],
            ["whatsapp_handed_date:max"],
        )
        self.daily_channels[gateway.id] = {
            channel.id: last for channel, last in groups
        }

    def held_until(self, gateway, channel, window_open, now):
        """The moment pacing frees a place for this message, or None if it
        may be handed to Meta now."""
        self._load(gateway, now)
        recent = [d for d in self.rate_dates[gateway.id] if d > now - RATE_WINDOW]
        if len(recent) >= max(gateway.whatsapp_automation_rate, 1):
            return min(recent) + RATE_WINDOW
        limit = gateway.whatsapp_automation_daily_limit
        if window_open or not limit:
            return None
        counted = {
            channel_id: last
            for channel_id, last in self.daily_channels[gateway.id].items()
            if last > now - DAILY_WINDOW
        }
        # A conversation already counted today is not a new recipient.
        if channel.id not in counted and len(counted) >= limit:
            return min(counted.values()) + DAILY_WINDOW
        return None

    def note(self, gateway, channel, window_open, now):
        self.rate_dates[gateway.id].append(now)
        if not window_open:
            self.daily_channels[gateway.id][channel.id] = now


class MailNotification(models.Model):
    _inherit = "mail.notification"

    # R88: the queue of the WhatsApp send job
    whatsapp_queued_date = fields.Datetime(
        string="Queued for WhatsApp",
        index="btree_not_null",
        readonly=True,
        help="Set while the message waits for the automation send job.",
    )
    # R89: when the send job handed the message to Meta, and whether the
    # recipient's service window was closed then.
    whatsapp_handed_date = fields.Datetime(
        string="Handed to WhatsApp", index="btree_not_null", readonly=True
    )
    whatsapp_window_closed = fields.Boolean(
        string="Sent outside the service window", readonly=True
    )

    # ------------------------------------------------------------
    # The WhatsApp send job (R88, R89)
    # ------------------------------------------------------------

    @api.model
    def _cron_automation_whatsapp_send(self):
        """Hand queued automation messages to Meta, oldest first, within the
        pacing of each gateway, committing after each one."""
        started = time.monotonic()
        queued = self.sudo().search(
            [
                ("whatsapp_queued_date", "!=", False),
                ("notification_type", "=", "gateway"),
                ("mail_message_id.model", "=", "discuss.channel"),
            ],
            order="whatsapp_queued_date, id",
        )
        pacing = _Pacing(self.env)
        wake_at = []
        for index, notification in enumerate(queued):
            if index and time.monotonic() - started >= SEND_TIME_BUDGET:
                _logger.info(
                    "Automation WhatsApp: time budget spent, %s queued messages "
                    "left for the next call",
                    len(queued) - index,
                )
                self._wake_automation_whatsapp_send()
                return
            if not notification.whatsapp_queued_date:
                continue
            channel = notification.gateway_channel_id
            gateway = channel.gateway_id
            if not gateway:
                notification._automation_whatsapp_drop(
                    self.env._("The WhatsApp conversation of this message is gone.")
                )
                continue
            now = fields.Datetime.now()
            window_open = channel._whatsapp_window_open(now)
            free_at = pacing.held_until(gateway, channel, window_open, now)
            if free_at:
                wake_at.append(free_at)
                continue
            try:
                with self.env.cr.savepoint():
                    notification._automation_whatsapp_hand(window_open, now)
            except Exception as error:
                # One message must not block the queue: it fails alone.
                _logger.exception(
                    "Automation WhatsApp: notification %s could not be sent",
                    notification.id,
                )
                self.env.invalidate_all()
                notification._automation_whatsapp_drop(str(error))
            pacing.note(gateway, channel, window_open, now)
            if not modules.module.current_test:
                self.env["ir.cron"]._commit_progress(processed=1)
        if wake_at:
            self._wake_automation_whatsapp_send(min(wake_at))

    @api.model
    def _wake_automation_whatsapp_send(self, at=None):
        cron = self.env.ref(SEND_JOB_CRON, raise_if_not_found=False)
        if cron:
            return cron.sudo()._trigger(at)
        return self.env["ir.cron.trigger"]

    def _automation_whatsapp_hand(self, window_open, now):
        """Hand one queued conversation notification to Meta, after checking
        consent again (R88). Its document twin gets the same result."""
        self.ensure_one()
        notification = self.sudo()
        twins = notification._whatsapp_siblings() - notification
        channel = notification.gateway_channel_id
        gateway = channel.gateway_id
        template = notification.whatsapp_template_id
        phone, bsuid = channel._whatsapp_recipient()
        block = self.env["automation.record.step"]._whatsapp_block(
            gateway, template, phone, bsuid
        )
        if block:
            failure_type, reason = block
            (notification | twins).write(
                {
                    "notification_status": "exception",
                    "failure_type": "unknown",
                    "failure_reason": reason,
                    "whatsapp_error_code": False,
                    "whatsapp_failure_class": errors.CONSENT
                    if failure_type != "whatsapp_bsuid"
                    else errors.PERMANENT,
                    "whatsapp_next_retry_date": False,
                    "whatsapp_queued_date": False,
                }
            )
            notification._automation_whatsapp_traces()._whatsapp_set_blocked(
                failure_type, reason
            )
        else:
            notification.write(
                {
                    "whatsapp_queued_date": False,
                    "whatsapp_handed_date": now,
                    "whatsapp_window_closed": not window_open,
                }
            )
            self.env["mail.gateway.whatsapp"]._whatsapp_deliver(
                gateway, notification, template
            )
            values = {
                name: notification[name]
                for name in (
                    "notification_status",
                    "failure_type",
                    "failure_reason",
                    "gateway_message_id",
                    *MIRRORED_FIELDS,
                )
            }
            values["whatsapp_template_id"] = notification.whatsapp_template_id.id
            values["whatsapp_queued_date"] = False
            twins.write(values)
        (notification | twins).mail_message_id._notify_message_notification_update()

    def _automation_whatsapp_drop(self, reason):
        """Take a queued message out of the queue as failed, with its twin and
        its trace, when it cannot be handed to Meta at all."""
        self.ensure_one()
        notifications = self.sudo() | self.sudo()._whatsapp_siblings()
        notifications.write(
            {
                "notification_status": "exception",
                "failure_type": "unknown",
                "failure_reason": reason,
                "whatsapp_failure_class": errors.PERMANENT,
                "whatsapp_next_retry_date": False,
                "whatsapp_queued_date": False,
            }
        )
        self._automation_whatsapp_traces()._whatsapp_set_failed(None, reason)

    def _automation_whatsapp_traces(self):
        if not self:
            return self.env["mailing.trace"]
        return (
            self.env["mailing.trace"]
            .sudo()
            .search([("whatsapp_notification_id", "in", self.ids)])
        )

    def _automation_whatsapp_sync_traces(self):
        """R88: after a delivery attempt (first send or WA's retry), the
        traces of the conversation notifications follow them."""
        traces_by_notification = defaultdict(lambda: self.env["mailing.trace"])
        for trace in self._automation_whatsapp_traces():
            traces_by_notification[trace.whatsapp_notification_id] |= trace
        for notification in self.sudo():
            traces = traces_by_notification[notification]
            if not traces:
                continue
            if notification.notification_status == "sent":
                traces._whatsapp_set_accepted(notification.gateway_message_id)
            elif (
                notification.notification_status == "exception"
                and not notification.whatsapp_next_retry_date
            ):
                if (
                    not notification.whatsapp_error_code
                    and notification.whatsapp_failure_class == errors.CONSENT
                ):
                    # R56 of the WA spec: a retry checks consent again
                    phone, bsuid = notification.gateway_channel_id._whatsapp_recipient()
                    block = self.env["automation.record.step"]._whatsapp_block(
                        notification.gateway_channel_id.gateway_id,
                        notification.whatsapp_template_id,
                        phone,
                        bsuid,
                    )
                    if block:
                        traces._whatsapp_set_blocked(*block)
                        continue
                traces._whatsapp_set_failed(
                    notification.whatsapp_error_code, notification.failure_reason
                )
