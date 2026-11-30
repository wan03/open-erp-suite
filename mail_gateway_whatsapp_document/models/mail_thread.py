# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.exceptions import UserError


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _whatsapp_get_channel(self, field_name, gateway):
        """Conversation of the record's contact (OCA). R13: an existing contact
        link of the contact on the gateway is kept, never a second one."""
        partner = self._whatsapp_get_partner() or self.env["res.partner"]
        Service = self.env["mail.gateway.whatsapp"]
        link = Service._whatsapp_partner_link(partner, gateway)
        if link:
            token = link.gateway_token
        else:
            number = (
                self._phone_format(number=self[field_name]) if field_name else False
            )
            if not number:
                raise UserError(
                    self.env._("This phone number is not valid for WhatsApp.")
                )
            token = number.replace("+", "")
            if partner:
                Service._whatsapp_create_link(partner, gateway, token)
        channel = Service._whatsapp_conversation(gateway.sudo(), token, partner)
        return channel.with_env(self.env)

    def _notify_get_recipients(self, message, msg_vals, **kwargs):
        """R10: a message sent from a document goes to the WhatsApp recipient
        and notifies the document's followers like any comment."""
        recipients = super()._notify_get_recipients(message, msg_vals, **kwargs)
        if not (
            self.env.context.get("whatsapp_document_send")
            and kwargs.get("gateway_notifications")
        ):
            return recipients
        others = dict(kwargs)
        others.pop("gateway_notifications")
        known = {recipient["id"] for recipient in recipients}
        followers = super()._notify_get_recipients(message, msg_vals, **others)
        return recipients + [r for r in followers if r["id"] not in known]

    def _whatsapp_composer_partner(self):
        """R11: the contact the composer writes to by default."""
        self.ensure_one()
        partner = self._whatsapp_get_partner()
        return partner or self.env["res.partner"]
