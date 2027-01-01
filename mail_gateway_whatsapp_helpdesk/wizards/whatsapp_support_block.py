# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import AccessError, UserError


class WhatsappSupportBlock(models.TransientModel):
    """R56: block, for support, the number of a ticket's conversation."""

    _name = "whatsapp.support.block"
    _description = "Block a WhatsApp number for support"

    ticket_id = fields.Many2one("helpdesk.ticket", required=True, ondelete="cascade")
    reason = fields.Text(required=True)

    def action_block(self):
        self.ensure_one()
        ticket = self.ticket_id
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(
                self.env._("Only WhatsApp agents can block a WhatsApp number.")
            )
        ticket.check_access("read")
        channel = ticket.sudo().whatsapp_channel_id
        if not channel:
            raise UserError(self.env._("This ticket has no WhatsApp conversation."))
        phone, bsuid = channel._whatsapp_recipient()
        # sudo: blocking fields are written only here and by managers
        self.env["mail.whatsapp.consent"].sudo()._whatsapp_record(
            channel.gateway_id.company_id,
            phone,
            bsuid,
            {
                "support_blocked": True,
                "support_block_reason": self.reason,
                "support_block_date": fields.Datetime.now(),
                "support_block_user_id": self.env.uid,
            },
        )
        return {"type": "ir.actions.act_window_close"}
