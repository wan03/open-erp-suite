# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class SaleRental(models.Model):
    _inherit = "sale.rental"

    # R110, R15: the deposit of the rental's order
    rental_deposit_id = fields.Many2one(
        related="start_order_id.rental_deposit_id", string="Security deposit"
    )
    rental_deposit_currency_id = fields.Many2one(
        related="start_order_id.currency_id", string="Deposit currency"
    )
    rental_deposit_required = fields.Monetary(
        related="start_order_id.rental_deposit_id.amount_required",
        string="Deposit required",
        currency_field="rental_deposit_currency_id",
    )
    rental_deposit_received = fields.Monetary(
        related="start_order_id.rental_deposit_id.amount_received",
        string="Deposit received",
        currency_field="rental_deposit_currency_id",
    )
    rental_deposit_held = fields.Monetary(
        related="start_order_id.rental_deposit_id.amount_held",
        string="Deposit held",
        currency_field="rental_deposit_currency_id",
    )
