# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    call_count = fields.Integer(string="Calls", compute="_compute_call_count")

    @api.depends_context("uid", "allowed_company_ids")
    def _compute_call_count(self):
        """R37: calls linked to the lead, as the user sees them."""
        Call = self.env["voip.call"]
        for lead in self:
            lead.call_count = (
                Call.search_count([("lead_id", "=", lead.id)]) if lead.id else 0
            )

    def action_view_calls(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "voip_oca.voip_call_act_window_list"
        )
        action["domain"] = [("lead_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        call_id = self.env.context.get("voip_link_call_id")
        if call_id and len(leads) == 1:
            self.env["voip.call"]._call_link_created_record(call_id, leads)
        return leads
