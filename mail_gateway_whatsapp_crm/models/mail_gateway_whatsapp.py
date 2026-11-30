# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging

from odoo import models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)


class MailGatewayWhatsappService(models.AbstractModel):
    _inherit = "mail.gateway.whatsapp"

    def _whatsapp_incoming_document(
        self, gateway, channel, author, phone, bsuid, contact
    ):
        """R61: the contact's open lead, or a new lead, when the gateway names a
        sales team."""
        team = gateway.whatsapp_lead_team_id
        if not team:
            return super()._whatsapp_incoming_document(
                gateway, channel, author, phone, bsuid, contact
            )
        try:
            with self.env.cr.savepoint():
                lead = self._whatsapp_lead_for(
                    gateway, team, author, phone, bsuid, contact
                )
                channel._whatsapp_set_document(lead)
        except (AccessError, UserError) as error:
            _logger.warning(
                "WhatsApp gateway %s: the webhook user could not create a lead: %s",
                gateway.name,
                error,
            )
            self.env.invalidate_all()
            return None
        return lead.sudo()

    def _whatsapp_lead_for(self, gateway, team, author, phone, bsuid, contact):
        Lead = self.env["crm.lead"]
        partner = author if author and author._name == "res.partner" else False
        company = team.company_id or gateway.company_id
        if partner:
            lead = Lead.search(
                [
                    ("partner_id", "=", partner.id),
                    ("type", "in", ("lead", "opportunity")),
                    ("won_status", "!=", "won"),
                    ("company_id", "in", [company.id, False]),
                ],
                order="create_date desc, id desc",
                limit=1,
            )
            if lead:
                return lead
        profile = contact.get("profile") or {}
        name = profile.get("name") or profile.get("username")
        number = f"+{phone}" if phone else False
        values = {
            "name": self.env._("WhatsApp: %(who)s", who=name or number or bsuid or ""),
            "team_id": team.id,
            "company_id": company.id or False,
            "medium_id": self.env.ref(
                "mail_gateway_whatsapp_crm.utm_medium_whatsapp"
            ).id,
            "source_id": False,
        }
        if partner:
            values["partner_id"] = partner.id
        else:
            values["contact_name"] = name or False
            values["phone"] = number
        return Lead.create(values)
