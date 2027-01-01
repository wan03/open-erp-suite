# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError

# R56: written only by the block and unblock actions
BLOCK_FIELDS = {
    "support_blocked",
    "support_block_reason",
    "support_block_date",
    "support_block_user_id",
}


class MailWhatsappConsent(models.Model):
    _inherit = "mail.whatsapp.consent"

    # R72
    privacy_notice_date = fields.Datetime(
        string="Privacy notice sent", readonly=True, copy=False
    )

    # R56
    support_blocked = fields.Boolean(
        string="Blocked for support", readonly=True, copy=False, tracking=True
    )
    support_block_reason = fields.Text(string="Reason", readonly=True, copy=False)
    support_block_date = fields.Datetime(string="Blocked on", readonly=True, copy=False)
    support_block_user_id = fields.Many2one(
        "res.users", string="Blocked by", readonly=True, copy=False
    )

    def _whatsapp_check_block_fields(self, vals):
        if BLOCK_FIELDS & set(vals) and not self.env.su:
            raise AccessError(
                self.env._(
                    "A number is blocked from its ticket and unblocked by a "
                    "helpdesk manager."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._whatsapp_check_block_fields(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._whatsapp_check_block_fields(vals)
        return super().write(vals)

    def action_whatsapp_support_unblock(self):
        """R56: only helpdesk managers unblock a number."""
        if not self.env.user.has_group("helpdesk_mgmt.group_helpdesk_manager"):
            raise AccessError(
                self.env._("Only helpdesk managers can unblock a number.")
            )
        self.check_access("write")
        self.sudo().write(
            {
                "support_blocked": False,
                "support_block_reason": False,
                "support_block_date": False,
                "support_block_user_id": False,
            }
        )
        return True

    @api.model
    def _whatsapp_block_reason(self, gateway, consent, template):
        """R70: under the basis ``service_relationship``, a utility template
        sent from a WhatsApp ticket, to its conversation, after the customer
        wrote there, needs no recorded opt-in. An opt-out still blocks (R76);
        marketing templates and other documents are unchanged."""
        reason = super()._whatsapp_block_reason(gateway, consent, template)
        if (
            not reason
            or consent.state == "opt_out"
            or template.category != "utility"
            or gateway.whatsapp_update_consent_basis != "service_relationship"
            or not gateway._whatsapp_legal_ready()
        ):
            return reason
        ticket_id = self.env.context.get("whatsapp_ticket_id")
        channel_id = self.env.context.get("whatsapp_ticket_channel_id")
        if not ticket_id or not channel_id:
            return reason
        ticket = self.env["helpdesk.ticket"].sudo().browse(ticket_id).exists()
        channel = self.env["discuss.channel"].sudo().browse(channel_id)
        if ticket and ticket._whatsapp_customer_wrote(channel):
            return False
        return reason
