# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _name = "helpdesk.ticket"
    _inherit = ["helpdesk.ticket", "mail.whatsapp.document.mixin"]

    # R12
    whatsapp_channel_id = fields.Many2one(
        "discuss.channel",
        string="WhatsApp conversation",
        index="btree_not_null",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    whatsapp_gateway_id = fields.Many2one(
        "mail.gateway",
        string="WhatsApp number",
        related="whatsapp_channel_id.gateway_id",
    )
    whatsapp_window_end = fields.Datetime(
        string="Service window end", related="whatsapp_channel_id.whatsapp_window_end"
    )
    whatsapp_window_summary = fields.Char(
        string="WhatsApp window", compute="_compute_whatsapp_window_summary"
    )
    # R13
    whatsapp_last_message_date = fields.Datetime(
        string="Last WhatsApp", readonly=True, copy=False
    )
    # R15
    whatsapp_from_channel = fields.Boolean(
        string="From WhatsApp",
        compute="_compute_whatsapp_from_channel",
        search="_search_whatsapp_from_channel",
    )
    # R24, used by the ticket limit of step 4 (R54)
    whatsapp_created_by_route = fields.Boolean(
        string="Opened by a WhatsApp message", readonly=True, copy=False
    )

    def _whatsapp_ticket_channel(self):
        return self.env.ref(
            "mail_gateway_whatsapp_helpdesk.helpdesk_ticket_channel_whatsapp",
            raise_if_not_found=False,
        )

    @api.depends("channel_id")
    def _compute_whatsapp_from_channel(self):
        channel = self._whatsapp_ticket_channel()
        for ticket in self:
            ticket.whatsapp_from_channel = (
                bool(channel) and ticket.channel_id == channel
            )

    def _search_whatsapp_from_channel(self, operator, value):
        if operator not in ("=", "!="):
            return NotImplemented
        channel = self._whatsapp_ticket_channel()
        positive = (operator == "=") == bool(value)
        return [("channel_id", "in" if positive else "not in", channel.ids)]

    @api.depends("whatsapp_channel_id", "whatsapp_window_end")
    @api.depends_context("uid", "tz")
    def _compute_whatsapp_window_summary(self):
        """R12: until when free messages may be sent, in the user's time zone."""
        now = fields.Datetime.now()
        for ticket in self:
            end = ticket.whatsapp_window_end
            if not ticket.whatsapp_channel_id:
                ticket.whatsapp_window_summary = False
            elif end and now < end:
                local = fields.Datetime.context_timestamp(ticket, end)
                ticket.whatsapp_window_summary = self.env._(
                    "Free messages until %(date)s",
                    date=local.strftime("%d/%m/%Y %H:%M"),
                )
            else:
                ticket.whatsapp_window_summary = self.env._(
                    "Templates only (24-hour window closed)"
                )

    def action_whatsapp_open_composer(self):
        """R61: only on tickets the user can read (OCA's record rules)."""
        self.check_access("read")
        return super().action_whatsapp_open_composer()

    def action_whatsapp_open_conversation(self):
        """R12: the ticket's conversation in Discuss."""
        self.ensure_one()
        self.check_access("read")
        channel = self.whatsapp_channel_id
        return {
            "type": "ir.actions.client",
            "tag": "mail.action_discuss",
            "params": {"active_id": f"discuss.channel_{channel.id}"},
        }

    def _whatsapp_touch(self, date):
        """R13: remember the date of the latest WhatsApp message."""
        for ticket in self.sudo():
            if not ticket.whatsapp_last_message_date or (
                date and date > ticket.whatsapp_last_message_date
            ):
                ticket.whatsapp_last_message_date = date

    def message_post(self, **kwargs):
        whatsapp = kwargs.get("gateway_type") == "whatsapp"
        if whatsapp and kwargs.get("message_type", "notification") == "comment":
            self._whatsapp_follow_assignee(kwargs.get("author_id"))
        message = super().message_post(**kwargs)
        if whatsapp:
            self._whatsapp_touch(message.date)
        return message

    def _whatsapp_follow_assignee(self, author_id):
        """R30: the assigned user is told of every customer message, even when
        removed from the followers by hand."""
        for ticket in self.sudo():
            partner = ticket.user_id.partner_id
            if (
                partner
                and partner.id != author_id
                and partner not in ticket.message_partner_ids
            ):
                ticket.message_subscribe(partner_ids=partner.ids)
