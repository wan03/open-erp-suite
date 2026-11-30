# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

from odoo import api, fields, models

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
