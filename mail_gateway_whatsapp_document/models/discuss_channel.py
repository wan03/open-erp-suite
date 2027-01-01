# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

import pytz
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

WINDOW = timedelta(hours=24)


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    whatsapp_user_id = fields.Char(string="WhatsApp BSUID", index=True, readonly=True)
    whatsapp_last_inbound_date = fields.Datetime(
        string="Last incoming WhatsApp message", readonly=True
    )
    whatsapp_window_end = fields.Datetime(
        string="Service window end", compute="_compute_whatsapp_window_end"
    )
    whatsapp_document_model = fields.Char(readonly=True)
    whatsapp_document_id = fields.Many2oneReference(
        model_field="whatsapp_document_model", readonly=True
    )
    whatsapp_document_date = fields.Datetime(readonly=True)

    @api.depends("whatsapp_last_inbound_date")
    def _compute_whatsapp_window_end(self):
        for channel in self:
            channel.whatsapp_window_end = (
                channel.whatsapp_last_inbound_date + WINDOW
                if channel.whatsapp_last_inbound_date
                else False
            )

    def _whatsapp_window_open(self, now=None):
        """R20: the window is open while now < last incoming time + 24 hours."""
        self.ensure_one()
        end = self.whatsapp_window_end
        return bool(end) and (now or fields.Datetime.now()) < end

    def _whatsapp_recipient(self):
        """R9, R31: (E.164 phone, BSUID) of the WhatsApp user of the
        conversation."""
        self.ensure_one()
        token = self.gateway_channel_token or ""
        if token.isdigit():
            return f"+{token}", self.whatsapp_user_id or False
        return False, self.whatsapp_user_id or token or False

    def _whatsapp_register_inbound(self, date):
        """R20: only incoming messages move the last incoming time."""
        for channel in self.sudo():
            if (
                not channel.whatsapp_last_inbound_date
                or channel.whatsapp_last_inbound_date < date
            ):
                channel.whatsapp_last_inbound_date = date

    def _whatsapp_set_document(self, record):
        """R41: remember the document that last sent a message."""
        self.sudo().write(
            {
                "whatsapp_document_model": record._name,
                "whatsapp_document_id": record.id,
                "whatsapp_document_date": fields.Datetime.now(),
            }
        )

    def _whatsapp_linked_document(self):
        """R42 step 2: the linked document, while the link is younger than the
        gateway's lifetime and the document exists and is active."""
        self.ensure_one()
        channel = self.sudo()
        days = channel.gateway_id.whatsapp_document_link_days
        if (
            not days
            or not channel.whatsapp_document_model
            or not channel.whatsapp_document_id
            or not channel.whatsapp_document_date
            or channel.whatsapp_document_model not in self.env
        ):
            return None
        if channel.whatsapp_document_date < fields.Datetime.now() - timedelta(
            days=days
        ):
            return None
        record = (
            self.env[channel.whatsapp_document_model]
            .sudo()
            .browse(channel.whatsapp_document_id)
            .exists()
        )
        if not record or ("active" in record._fields and not record.active):
            return None
        return record

    # ------------------------------------------------------------------
    # Hand-over commands (S1-R4 and R26-R27 of
    # specs/mail_gateway_whatsapp_helpdesk.md)
    # ------------------------------------------------------------------
    @api.model
    def _whatsapp_command_argument(self, body, command):
        """The text after ``/<command>`` in a command's body, stripped."""
        text = (body or "").strip()
        prefix = f"/{command}"
        if text.startswith(prefix):
            text = text[len(prefix) :]
        return text.strip()

    def _whatsapp_check_command(self):
        """A hand-over command runs only in a WhatsApp conversation the user
        can read."""
        self.ensure_one()
        self.check_access("read")
        channel = self.sudo()
        if channel.channel_type != "gateway" or channel.gateway_id.gateway_type != (
            "whatsapp"
        ):
            raise UserError(
                self.env._("This command works only in WhatsApp conversations.")
            )
        return channel.gateway_id

    def _whatsapp_transcript(self, limit=20):
        """R27: the last messages of the conversation that are not internal
        notes, oldest first, one HTML paragraph each, dates in the user's
        timezone."""
        self.ensure_one()
        note = self.env.ref("mail.mt_note")
        messages = (
            self.env["mail.message"]
            .sudo()
            .search(
                [
                    ("model", "=", "discuss.channel"),
                    ("res_id", "=", self.id),
                    ("message_type", "=", "comment"),
                    ("subtype_id", "!=", note.id),
                ],
                order="date desc, id desc",
                limit=limit,
            )
        )
        timezone = pytz.timezone(self.env.user.tz or "UTC")
        lines = []
        for message in reversed(messages):
            when = (
                pytz.utc.localize(message.date)
                .astimezone(timezone)
                .strftime("%d/%m/%Y %H:%M")
            )
            author = (
                message.author_id.name
                or message.author_guest_id.name
                or message.email_from
                or ""
            )
            text = html2plaintext(message.body or "").strip()
            names = ", ".join(message.attachment_ids.mapped("name"))
            if names:
                text = f"{text} ({names})" if text else f"({names})"
            lines.append(Markup("<p><b>%s %s:</b> %s</p>") % (when, author, text))
        return Markup("").join(lines)

    def _whatsapp_hand_over(self, record, channel_note, previous_note):
        """S1-R4, R26: move the document link of the conversation to
        ``record`` and leave internal notes, without any call to Meta: one in
        the conversation and one on the previously linked document, if any
        and if it is another record."""
        self.ensure_one()
        channel = self.sudo()
        previous = None
        if (
            channel.whatsapp_document_model
            and channel.whatsapp_document_id
            and channel.whatsapp_document_model in self.env
        ):
            previous = (
                self.env[channel.whatsapp_document_model]
                .sudo()
                .browse(channel.whatsapp_document_id)
                .exists()
            )
        self._whatsapp_set_document(record)
        author = self.env.user.partner_id
        channel.with_context(no_gateway_notification=True).message_post(
            body=channel_note,
            author_id=author.id,
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )
        if previous and previous != record and hasattr(previous, "message_post"):
            # sudo: the note tells the previous document's followers where
            # the conversation went; the agent may not post there.
            previous.sudo().message_post(
                body=previous_note,
                author_id=author.id,
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
