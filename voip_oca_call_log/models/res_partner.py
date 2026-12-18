# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import re

from odoo import api, fields, models
from odoo.fields import Domain


class ResPartner(models.Model):
    _inherit = "res.partner"

    call_count = fields.Integer(string="Calls", compute="_compute_call_count")

    @api.depends_context("uid", "allowed_company_ids")
    def _compute_call_count(self):
        """R37: calls of the partner or of its contacts, as the user sees
        them."""
        Call = self.env["voip.call"]
        for partner in self:
            partner.call_count = (
                Call.search_count(partner._call_domain()) if partner.id else 0
            )

    def _call_domain(self):
        self.ensure_one()
        return [("partner_id", "child_of", self.id)]

    def action_view_calls(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "voip_oca.voip_call_act_window_list"
        )
        action["domain"] = self._call_domain()
        action["context"] = {"create": False}
        return action

    @api.model
    def voip_get_contacts(self, _search, offset, limit):
        """R4: the widget's contact search also matches numbers written
        differently, through Community's phone search."""
        if not _search or not self._call_looks_like_number(_search):
            return super().voip_get_contacts(_search, offset, limit)
        domain = Domain("phone", "!=", False) & (
            Domain("name", "ilike", _search)
            | Domain("phone", "ilike", _search)
            | Domain("email", "ilike", _search)
            | Domain("phone_mobile_search", "ilike", _search)
        )
        contacts = self.search(domain, offset=offset, limit=limit)
        return {"res.partner": [contact.format_partner() for contact in contacts]}

    @api.model
    def _call_looks_like_number(self, text):
        digits = re.sub(r"[\s\-.()/+]", "", text or "")
        return len(digits) >= 3 and digits.isdigit()

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        call_id = self.env.context.get("voip_link_call_id")
        if call_id and len(partners) == 1:
            self.env["voip.call"]._call_link_created_record(call_id, partners)
        return partners
