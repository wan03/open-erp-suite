# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class PaymentChargeAssignOrder(models.TransientModel):
    """R64: "Asignar a un pedido"."""

    _name = "payment.charge.assign.order"
    _description = "Assign a charge to an order"

    charge_id = fields.Many2one(
        "payment.charge.request", required=True, readonly=True, ondelete="cascade"
    )
    allowed_order_ids = fields.Many2many(
        "sale.order", compute="_compute_allowed_order_ids"
    )
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Order",
        domain="[('id', 'in', allowed_order_ids)]",
    )

    @api.depends("charge_id")
    def _compute_allowed_order_ids(self):
        for wizard in self:
            charge = wizard.charge_id
            wizard.allowed_order_ids = (
                self.env["sale.order"].search(charge._get_assignable_orders_domain())
                if charge
                else False
            )

    def action_assign(self):
        self.ensure_one()
        self.charge_id._assign_order(self.sale_order_id)
        return {"type": "ir.actions.act_window_close"}
