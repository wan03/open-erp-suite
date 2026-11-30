# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Leads as an identification source (specs/voip_oca_crm.md R33-R38)."""

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_amount

from odoo.addons.voip_oca_call_log.models.voip_call import IDENTIFICATION_LIMIT


class VoipCall(models.Model):
    _inherit = "voip.call"

    lead_id = fields.Many2one(
        "crm.lead",
        string="Lead",
        compute="_compute_lead_id",
        store=True,
        index=True,
        ondelete="set null",
    )
    team_id = fields.Many2one(
        related="lead_id.team_id", string="Sales team", store=True, index=True
    )

    @api.depends("res_model", "res_id")
    def _compute_lead_id(self):
        """R38."""
        Lead = self.env["crm.lead"].sudo()
        for call in self:
            lead = Lead
            if call.res_model == "crm.lead" and call.res_id:
                lead = Lead.browse(call.res_id).exists()
            call.lead_id = lead

    @api.model
    def _call_identification_sources(self):
        """R9, R33: open leads and opportunities, after contacts."""
        return super()._call_identification_sources() + [
            {
                "model": "crm.lead",
                "sequence": 20,
                "domain": [("won_status", "=", "pending")],
            }
        ]

    @api.model
    def _call_identification_extend(self, identification):
        """R10: the open leads of the best partner are listed too."""
        identification = super()._call_identification_extend(identification)
        leads = identification["records"].get("crm.lead", self.env["crm.lead"])
        partner = identification["best_partner"]
        if partner:
            leads |= self.env["crm.lead"].search(
                Domain("partner_id", "=", partner.id)
                & Domain("won_status", "=", "pending"),
                order="write_date desc, id desc",
                limit=IDENTIFICATION_LIMIT,
            )
        identification["leads"] = leads.sorted(
            lambda lead: (lead.write_date, lead.id), reverse=True
        )[:IDENTIFICATION_LIMIT]
        return identification

    @api.model
    def _call_identification_link(self, identification):
        """R11: exactly one open lead listed: link the lead."""
        leads = identification.get("leads")
        if leads and len(leads) == 1:
            return leads
        return super()._call_identification_link(identification)

    @api.model
    def _call_identification_format(self, identification):
        """R34: name, stage, salesperson and expected revenue of each lead."""
        data = super()._call_identification_format(identification)
        data["leads"] = [
            {
                "id": lead.id,
                "name": lead.name,
                "stage": lead.stage_id.name or "",
                "user": lead.user_id.name or "",
                "expected_revenue": format_amount(
                    self.env, lead.expected_revenue, lead.company_currency
                )
                if lead.company_currency
                else str(lead.expected_revenue),
            }
            for lead in identification.get("leads", self.env["crm.lead"])
        ]
        return data

    def format_call(self):
        data = super().format_call()
        data["leadDefaults"] = {
            "default_phone": self.phone_display or self.phone_number or "",
            "default_user_id": self.user_id.id,
        }
        return data
