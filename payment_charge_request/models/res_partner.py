# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    charge_request_count = fields.Integer(
        string="Charges", compute="_compute_charge_request_count"
    )

    def _compute_charge_request_count(self):
        charge_model = self.env["payment.charge.request"]
        if not charge_model.has_access("read"):
            self.charge_request_count = 0
            return
        for partner in self:
            # A contact that is not saved yet has no charges
            commercial = partner.commercial_partner_id._origin
            partner.charge_request_count = (
                charge_model.search_count(
                    [("commercial_partner_id", "=", commercial.id)]
                )
                if commercial
                else 0
            )

    def action_open_charge_wizard(self):
        """R1.1: "Charge" from any contact."""
        self.ensure_one()
        return self.env["payment.charge.request.wizard"]._action_open(self)

    def action_view_charge_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_request"
        )
        action["domain"] = [
            ("commercial_partner_id", "=", self.commercial_partner_id.id)
        ]
        action["context"] = {"create": False}
        return action
