# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models


class WhatsappComposer(models.TransientModel):
    _inherit = "whatsapp.composer"

    @api.model
    def _whatsapp_default_gateway(self, gateways, record):
        """R11: for a ticket, the gateway of its conversation, else a support
        gateway of its team, else the base rule."""
        if record and record._name == "helpdesk.ticket":
            ticket = record.sudo()
            available = gateways.sudo()
            gateway = ticket.whatsapp_channel_id.gateway_id
            if gateway and gateway in available:
                return gateway.sudo(False)
            support = available.filtered(
                lambda g: g.whatsapp_route == "support"
                and ticket.team_id
                and g.whatsapp_ticket_team_id == ticket.team_id
            )
            if support:
                return support[:1].sudo(False)
        return super()._whatsapp_default_gateway(gateways, record)
