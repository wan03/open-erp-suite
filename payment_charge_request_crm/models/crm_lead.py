# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    charge_request_ids = fields.One2many(
        "payment.charge.request",
        "lead_id",
        string="Charges of the opportunity",
        readonly=True,
    )
    charge_count = fields.Integer(string="Charges", compute="_compute_charge_count")
    charge_amount_collected = fields.Monetary(
        string="Collected",
        currency_field="company_currency",
        compute="_compute_charge_amount_collected",
        store=True,
        help="Net of the opportunity's charges, in the company's currency.",
    )
    can_charge = fields.Boolean(compute="_compute_can_charge")

    @api.depends("charge_request_ids.amount_net_company")
    def _compute_charge_amount_collected(self):
        """R91: the sum of the charges' net, each payment converted at the
        rate of its date (R51)."""
        for lead in self:
            lead.charge_amount_collected = sum(
                lead.sudo().charge_request_ids.mapped("amount_net_company")
            )

    def _compute_charge_count(self):
        """R90.1: the charges of the opportunity the user may read."""
        charge_model = self.env["payment.charge.request"]
        if not charge_model.has_access("read"):
            self.charge_count = 0
            return
        counts = dict(
            charge_model._read_group(
                [("lead_id", "in", self.ids)], ["lead_id"], ["__count"]
            )
        )
        for lead in self:
            lead.charge_count = counts.get(lead, 0)

    @api.depends("type", "active", "won_status")
    def _compute_can_charge(self):
        """R1.4: active opportunities, not won or lost."""
        for lead in self:
            lead.can_charge = bool(
                lead.type == "opportunity"
                and lead.active
                and lead.won_status == "pending"
            )

    def action_open_charge_wizard(self):
        """R1.4: "Cobrar" on an opportunity."""
        self.ensure_one()
        return self.env["payment.charge.request.wizard"]._action_open(self)

    def action_view_charge_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_request"
        )
        action["domain"] = [("lead_id", "=", self.id)]
        action["context"] = {"create": False}
        return action
