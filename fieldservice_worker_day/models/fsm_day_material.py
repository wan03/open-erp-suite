# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class FsmDayMaterial(models.Model):
    """R65-R67: material used on an order, recorded from the phone. It
    creates no stock move, delivery or sale line (Q1)."""

    _name = "fsm.day.material"
    _inherit = ["fsm.worksheet.retention.mixin"]
    _description = "Material Used on a Field Service Order"
    _order = "order_id, id"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    product_id = fields.Many2one("product.product", readonly=True)
    description = fields.Char(readonly=True)
    quantity = fields.Float(digits="Product Unit", readonly=True)
    uom_id = fields.Many2one("uom.uom", string="Unit", readonly=True)
    user_id = fields.Many2one("res.users", string="Technician", readonly=True)
    client_id = fields.Char(string="Phone Reference", readonly=True, index=True)
    device_id = fields.Char(string="Device", readonly=True)
    active = fields.Boolean(default=True, readonly=True)
    name = fields.Char(compute="_compute_name")

    @api.depends("product_id", "description")
    def _compute_name(self):
        for material in self:
            material.name = material.product_id.display_name or material.description

    def _fsm_day_quantity_text(self):
        """R2, R67: the quantity with a dot and no trailing zeros."""
        self.ensure_one()
        text = f"{self.quantity:.6f}".rstrip("0").rstrip(".")
        return text or "0"

    def _fsm_day_office_change(self):
        """R73: a change of materials made outside the phone voids the
        signature."""
        if not self.env.context.get("fsm_day_phone_change"):
            self.sudo().order_id._fsm_day_supersede_signature()

    @api.model_create_multi
    def create(self, vals_list):
        materials = super().create(vals_list)
        materials._fsm_day_office_change()
        return materials

    def write(self, vals):
        result = super().write(vals)
        self._fsm_day_office_change()
        return result
