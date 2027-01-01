# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class RentalExtendWizard(models.TransientModel):
    """R18: a quotation that extends a rental, also after its due date."""

    _name = "rental.extend.wizard"
    _description = "Extend a rental"

    rental_id = fields.Many2one("sale.rental", required=True, ondelete="cascade")
    start_date = fields.Date(compute="_compute_start_date")
    end_date = fields.Date(string="New end date", required=True)

    @api.depends("rental_id.end_date")
    def _compute_start_date(self):
        for wizard in self:
            end = wizard.rental_id.end_date
            wizard.start_date = end + timedelta(days=1) if end else False

    def action_create_quotation(self):
        self.ensure_one()
        rental = self.rental_id
        if not self.start_date or self.end_date < self.start_date:
            raise UserError(
                self.env._(
                    "The new end date must be on or after %(date)s.",
                    date=self.start_date,
                )
            )
        order = rental.start_order_id
        line_vals = {
            "product_id": rental.rental_product_id.id,
            "rental": True,
            "rental_type": "rental_extension",
            "extension_rental_id": rental.id,
            "rental_qty": rental.rental_qty,
            "start_date": self.start_date,
            "end_date": self.end_date,
        }
        units = (
            self.env["sale.order.line"]
            .new({**line_vals, "order_id": order.id})
            ._get_number_of_time_unit()
        ) or ((self.end_date - self.start_date).days + 1)
        line_vals["product_uom_qty"] = rental.rental_qty * units
        quotation = self.env["sale.order"].create(
            {
                "partner_id": order.partner_id.id,
                "partner_invoice_id": order.partner_invoice_id.id,
                "partner_shipping_id": order.partner_shipping_id.id,
                "company_id": order.company_id.id,
                "warehouse_id": order.warehouse_id.id,
                "type_id": order.type_id.id,
                "pricelist_id": order.pricelist_id.id,
                "user_id": order.user_id.id,
                "origin": order.name,
                "order_line": [Command.create(line_vals)],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "view_mode": "form",
            "res_id": quotation.id,
        }
