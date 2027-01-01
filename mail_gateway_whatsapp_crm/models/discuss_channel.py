# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.exceptions import AccessError, UserError


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def execute_command_ventas(self, **kwargs):
        """S1-R4: link the WhatsApp conversation to a lead: the author's open
        lead in the gateway's lead team, a new one, or the lead whose id
        follows the command."""
        self.ensure_one()
        user = self.env.user
        if not (
            user.has_group("mail_gateway.gateway_user")
            and user.has_group("sales_team.group_sale_salesman")
        ):
            raise AccessError(
                self.env._("Only WhatsApp agents who sell can use this command.")
            )
        gateway = self._whatsapp_check_command()
        team = gateway.whatsapp_lead_team_id
        if not team:
            raise UserError(self.env._("This number has no sales team for hand-overs."))
        argument = self._whatsapp_command_argument(kwargs.get("body"), "ventas")
        if argument:
            lead = self._whatsapp_command_lead(argument)
        else:
            lead = self._whatsapp_command_new_lead(gateway, team)
        name = lead.sudo().name
        self._whatsapp_hand_over(
            lead,
            self.env._("Conversation linked to %(lead)s.", lead=name),
            self.env._("The WhatsApp conversation moved to %(lead)s.", lead=name),
        )
        return lead.id

    def _whatsapp_command_lead(self, argument):
        """S1-R4: the lead named by its id, if the user can read it."""
        lead = self.env["crm.lead"]
        if argument.isdigit():
            lead = lead.browse(int(argument)).sudo().exists().sudo(False)
        if not lead:
            raise UserError(self.env._("No lead %(text)s was found.", text=argument))
        lead.check_access("read")
        return lead

    def _whatsapp_command_new_lead(self, gateway, team):
        """S1-R4: the author's open lead in the lead team, else a new lead
        made as R61 step 2 does, by the current user, with the transcript."""
        channel = self.sudo()
        Service = self.env["mail.gateway.whatsapp"]
        partner = channel._get_gateway_partner()
        company = team.company_id or gateway.company_id
        if partner:
            lead = Service._whatsapp_open_lead(partner, company, team=team)
            if lead:
                return lead
        phone, bsuid = channel._whatsapp_recipient()
        guest = channel._get_gateway_guest()
        name = partner.name or guest.name
        values = Service._whatsapp_lead_values(
            team,
            company,
            partner,
            (phone or "").lstrip("+"),
            bsuid,
            {"profile": {"name": name}} if name else {},
        )
        values["description"] = channel._whatsapp_transcript()
        return self.env["crm.lead"].create(values)
