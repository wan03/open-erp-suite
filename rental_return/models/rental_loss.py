# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class RentalLoss(models.Model):
    """R20: a declaration that rented items are lost."""

    _name = "rental.loss"
    _description = "Rental loss declaration"
    _order = "moment desc, id desc"
    _check_company_auto = True

    rental_id = fields.Many2one(
        "sale.rental",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="rental_id.company_id",
        store=True,
        index=True,
        precompute=True,
    )
    order_id = fields.Many2one(
        "sale.order", related="rental_id.start_order_id", store=True, string="Order"
    )
    product_id = fields.Many2one(
        "product.product", related="rental_id.rented_product_id", string="Product"
    )
    currency_id = fields.Many2one("res.currency", related="order_id.currency_id")
    quantity = fields.Float(required=True, digits="Product Unit", readonly=True)
    moment = fields.Datetime(
        string="Declared at",
        required=True,
        readonly=True,
        help="Late fees for these items run until this moment.",
    )
    amount = fields.Monetary(string="Loss amount", readonly=True)
    reason = fields.Text(readonly=True)
    treatment = fields.Selection(
        [("sale_of_goods", "Sale of the item"), ("compensation", "Compensation")],
        readonly=True,
    )
    scrap_id = fields.Many2one("stock.scrap", readonly=True)
    move_id = fields.Many2one("stock.move", string="Stock move", readonly=True)
    charge_ids = fields.One2many("rental.charge", "loss_id", string="Charges")
