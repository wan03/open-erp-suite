# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

# R123: what a line says on the quotation. Quantities delivered or invoiced are
# not part of the document sent to sign.
WATCHED_LINE_FIELDS = {
    "product_id",
    "product_template_id",
    "name",
    "product_uom_qty",
    "product_uom_id",
    "price_unit",
    "discount",
    "tax_ids",
    "display_type",
    "sequence",
}


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.order_id._sign_workflow_lines_changed()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if WATCHED_LINE_FIELDS & set(vals):
            self.order_id._sign_workflow_lines_changed()
        return result

    def unlink(self):
        orders = self.order_id
        result = super().unlink()
        orders.exists()._sign_workflow_lines_changed()
        return result
