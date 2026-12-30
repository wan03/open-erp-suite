# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import api, fields, models

# R90: statuses of a trace that Meta accepted, from the least to the most
# advanced; a status never moves a trace back down this list.
ACCEPTED_RANK = {"pending": 1, "sent": 2, "open": 3, "reply": 4}
# R88, R90: a failure moves a trace to ``error`` or ``bounce`` from any of
# these statuses.
FAILABLE = ("outgoing", "pending", "sent", "open", "reply")
# WA spec section 3.4: "not a WhatsApp user"
NOT_A_WHATSAPP_USER = 131026
# R91 (Q14): an unquoted reply is credited to an automation message sent in
# the 72 hours before it.
REPLY_WINDOW = timedelta(hours=72)


class MailingTrace(models.Model):
    _inherit = "mailing.trace"

    trace_type = fields.Selection(
        selection_add=[("whatsapp", "WhatsApp")], ondelete={"whatsapp": "set default"}
    )
    # R84: the block reasons of a WhatsApp send.
    failure_type = fields.Selection(
        selection_add=[
            ("whatsapp_number_missing", "No WhatsApp number"),
            ("whatsapp_number_format", "Invalid WhatsApp number"),
            ("whatsapp_no_contact", "No contact for WhatsApp"),
            ("whatsapp_no_consent", "No WhatsApp opt-in"),
            ("whatsapp_opt_out", "Opted out of WhatsApp"),
            ("whatsapp_marketing_stopped", "WhatsApp marketing stopped"),
            ("whatsapp_bsuid", "WhatsApp user known only by user ID"),
        ]
    )
    # R86
    whatsapp_notification_id = fields.Many2one(
        "mail.notification",
        string="WhatsApp notification",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        help="Notification of the WhatsApp conversation message that Meta gets.",
    )
    whatsapp_channel_id = fields.Many2one(
        "discuss.channel",
        string="WhatsApp conversation",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
    )

    # ------------------------------------------------------------
    # Changes of WhatsApp traces (R88, R90, R91)
    # ------------------------------------------------------------

    def _whatsapp_steps(self):
        return self.automation_record_step_id.sudo()

    def _whatsapp_set_accepted(self, wamid):
        """R88: Meta accepted the message (``pending``, "Sent")."""
        traces = self.filtered(lambda t: t.trace_status == "outgoing")
        traces.write(
            {
                "trace_status": "pending",
                "sent_datetime": fields.Datetime.now(),
                "message_id": wamid,
                "failure_type": False,
                "failure_reason": False,
            }
        )
        return traces

    def _whatsapp_advance(self, status, values=None):
        """Move accepted traces forward to ``status``, never backwards (R90)."""
        rank = ACCEPTED_RANK[status]
        traces = self.filtered(
            lambda t: t.trace_status in ACCEPTED_RANK
            and ACCEPTED_RANK[t.trace_status] < rank
        )
        traces.write(dict(values or {}, trace_status=status))
        return traces

    def _whatsapp_set_delivered(self):
        """R90: ``delivered`` makes the trace ``sent`` ("Delivered")."""
        return self._whatsapp_advance("sent")

    def _whatsapp_set_read(self, read_date):
        """R90: ``read`` makes the trace ``open``; the first read sets the open
        time and activates the "read" children (R92)."""
        first = self.filtered(
            lambda t: not t.open_datetime and t.trace_status in ACCEPTED_RANK
        )
        first.write({"open_datetime": read_date})
        self._whatsapp_advance("open")
        first._whatsapp_steps()._set_whatsapp_read()
        return first

    def _whatsapp_set_replied(self, reply_date):
        """R91: a reply marks the trace ``reply`` once, and counts as a read."""
        traces = self.filtered(
            lambda t: t.trace_status in ACCEPTED_RANK and t.trace_status != "reply"
        )
        if not traces:
            return traces
        unread = traces.filtered(lambda t: not t.open_datetime)
        unread.write({"open_datetime": reply_date})
        traces._whatsapp_advance("reply", {"reply_datetime": reply_date})
        steps = traces._whatsapp_steps()
        steps._set_whatsapp_read()
        steps._set_whatsapp_replied()
        return traces

    def _whatsapp_set_failed(self, code, reason):
        """R88, R90: Meta refused the message, for good."""
        traces = self.filtered(lambda t: t.trace_status in FAILABLE)
        traces.write(
            {
                "trace_status": "bounce" if code == NOT_A_WHATSAPP_USER else "error",
                "failure_type": "unknown",
                "failure_reason": reason or False,
            }
        )
        traces._whatsapp_steps()._set_whatsapp_failed()
        return traces

    def _whatsapp_set_blocked(self, failure_type, reason):
        """R84, R88: the send was blocked before it reached Meta."""
        traces = self.filtered(lambda t: t.trace_status in FAILABLE)
        traces.write(
            {
                "trace_status": "cancel",
                "failure_type": failure_type,
                "failure_reason": reason,
            }
        )
        traces._whatsapp_steps()._set_whatsapp_failed()
        return traces

    @api.model
    def _whatsapp_register_reply(self, channel, reply_date, quoted_wamid=False):
        """R91: the trace of the automation message an incoming message
        quotes, else the latest one of the conversation that Meta accepted in
        the 72 hours before it, becomes ``reply``."""
        Trace = self.sudo()
        trace = Trace
        if quoted_wamid:
            notifications = (
                self.env["mail.notification"]
                .sudo()
                .search(
                    [
                        ("gateway_channel_id", "=", channel.id),
                        ("gateway_message_id", "=", quoted_wamid),
                    ]
                )
            )
            if notifications:
                trace = Trace.search(
                    [("whatsapp_notification_id", "in", notifications.ids)],
                    order="id desc",
                    limit=1,
                )
        if not trace:
            trace = Trace.search(
                [
                    ("whatsapp_channel_id", "=", channel.id),
                    ("trace_type", "=", "whatsapp"),
                    ("sent_datetime", ">=", reply_date - REPLY_WINDOW),
                    ("sent_datetime", "<=", reply_date),
                ],
                order="sent_datetime desc, id desc",
                limit=1,
            )
        return trace._whatsapp_set_replied(reply_date)
