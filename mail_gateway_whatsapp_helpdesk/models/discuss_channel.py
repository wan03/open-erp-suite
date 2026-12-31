# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.mail.tools.discuss import Store


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    # R52: no second out-of-hours reply before this time
    whatsapp_closed_reply_until = fields.Datetime(
        string="Out-of-hours reply sent until", readonly=True, copy=False
    )

    # ------------------------------------------------------------------
    # Document link (R12, R21)
    # ------------------------------------------------------------------
    def _whatsapp_set_document(self, record):
        """R12: a ticket remembers the conversation that last reached it."""
        result = super()._whatsapp_set_document(record)
        if record._name == "helpdesk.ticket" and len(self) == 1:
            record.sudo().whatsapp_channel_id = self.id
        return result

    def _whatsapp_linked_ticket(self):
        """The ticket of the document link, if the link points to one."""
        self.ensure_one()
        channel = self.sudo()
        if (
            channel.whatsapp_document_model != "helpdesk.ticket"
            or not channel.whatsapp_document_id
        ):
            return None
        return (
            self.env["helpdesk.ticket"]
            .sudo()
            .browse(channel.whatsapp_document_id)
            .exists()
        )

    def _whatsapp_linked_document(self):
        """R21: an open linked ticket gets the message whatever the link's
        age; a closed one never does (R22-R24 decide). Other documents follow
        the base rules."""
        self.ensure_one()
        ticket = self._whatsapp_linked_ticket()
        if ticket is None:
            return super()._whatsapp_linked_document()
        if ticket and ticket.active and not ticket.stage_id.closed:
            return ticket
        return None

    # ------------------------------------------------------------------
    # Agent replies from Discuss (R14)
    # ------------------------------------------------------------------
    def message_post(self, **kwargs):
        message = super().message_post(**kwargs)
        if (
            len(self) == 1
            and self.channel_type == "gateway"
            and not self.env.context.get("no_gateway_notification")
            and not kwargs.get("gateway_message_id")
            and message.message_type == "comment"
        ):
            self._whatsapp_copy_agent_reply(message)
        return message

    def _whatsapp_copy_agent_reply(self, message):
        """R14: a message an agent writes in the conversation is also kept on
        the linked open ticket, without a second send."""
        channel = self.sudo()
        if channel.gateway_id.gateway_type != "whatsapp":
            return
        author_users = message.sudo().author_id.user_ids
        if not author_users or all(author_users.mapped("share")):
            return
        ticket = self._whatsapp_linked_document()
        if not ticket or ticket._name != "helpdesk.ticket":
            return
        attachments = [
            (attachment.name, attachment.raw)
            for attachment in message.sudo().attachment_ids
        ]
        copy = (
            ticket.sudo()
            .with_context(mail_post_autofollow_author_skip=True)
            .message_post(
                body=message.body,
                author_id=message.author_id.id,
                gateway_type="whatsapp",
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
                attachments=attachments,
            )
        )
        message.sudo().gateway_message_id = copy
        Store(bus_channel=message._bus_channel()).add(
            message, {"gateway_thread_data": message.sudo().gateway_thread_data}
        ).bus_send()

    # ------------------------------------------------------------------
    # /soporte (R26)
    # ------------------------------------------------------------------
    def execute_command_soporte(self, **kwargs):
        """R26: link the conversation to the contact's open ticket, a reopened
        or a new one, or to the ticket whose number follows the command."""
        self.ensure_one()
        user = self.env.user
        if not (
            user.has_group("mail_gateway.gateway_user")
            and user.has_group("helpdesk_mgmt.group_helpdesk_user_own")
        ):
            raise AccessError(
                self.env._(
                    "Only WhatsApp agents who work on tickets can use this command."
                )
            )
        gateway = self._whatsapp_check_command()
        argument = self._whatsapp_command_argument(kwargs.get("body"), "soporte")
        Service = self.env["mail.gateway.whatsapp"]
        if argument:
            ticket = self._whatsapp_command_ticket(gateway, argument)
            if ticket.stage_id.closed:
                Service._whatsapp_reopen_ticket(gateway, ticket)
        else:
            team = gateway.whatsapp_ticket_team_id
            if not team:
                raise UserError(
                    self.env._("This number has no support team for hand-overs.")
                )
            partner = self._whatsapp_command_partner(gateway)
            ticket = Service._whatsapp_ticket_for(gateway, team, self, partner, None)
        number = ticket.sudo().number
        self._whatsapp_hand_over(
            ticket,
            self.env._(
                "Conversation linked to ticket %(ticket)s.",
                ticket=ticket._get_html_link(title=number),
            ),
            self.env._(
                "The WhatsApp conversation moved to ticket %(ticket)s.",
                ticket=ticket._get_html_link(title=number),
            ),
        )
        return ticket.id

    def _whatsapp_command_ticket(self, gateway, argument):
        """R26: the ticket of that number, of the gateway's company (or none),
        if the user can read it."""
        domain = [("number", "=", argument)]
        if gateway.company_id:
            domain.append(("company_id", "in", [gateway.company_id.id, False]))
        ticket = (
            self.env["helpdesk.ticket"]
            .sudo()
            .with_context(active_test=False)
            .search(domain, limit=1)
        )
        if not ticket:
            raise UserError(self.env._("No ticket %(text)s was found.", text=argument))
        ticket = ticket.sudo(False)
        ticket.check_access("read")
        return ticket

    def _whatsapp_command_partner(self, gateway):
        """R26: the contact of the conversation; for an unknown number, a
        contact made as R53 does, by the current user."""
        channel = self.sudo()
        partner = channel._get_gateway_partner()
        if partner:
            return partner.sudo(False)
        phone, bsuid = channel._whatsapp_recipient()
        guest = channel._get_gateway_guest()
        return self.env["mail.gateway.whatsapp"]._whatsapp_support_contact(
            gateway,
            channel,
            (phone or "").lstrip("+") or False,
            bsuid,
            guest.name if guest else False,
        )
