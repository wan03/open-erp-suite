# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class SaleRental(models.Model):
    _inherit = "sale.rental"

    late_fee_currency_id = fields.Many2one(
        "res.currency", related="start_order_id.currency_id", string="Currency"
    )
    # R67
    late_fee_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Late-fee policy",
        compute="_compute_late_fee_policy",
    )
    late_fee_policy_origin = fields.Char(
        string="Policy found", compute="_compute_late_fee_policy"
    )
    # R76: not stored
    late_fee_estimate = fields.Monetary(
        string="Estimated charge to date",
        currency_field="late_fee_currency_id",
        compute="_compute_late_fee_estimate",
        help="The late-return charge of the items still out if they came back "
        "now.",
    )

    @api.depends("rented_product_id", "company_id")
    def _compute_late_fee_policy(self):
        for rental in self:
            rental.late_fee_policy_id = False
            rental.late_fee_policy_origin = False

    @api.depends("due_at", "qty_pending")
    def _compute_late_fee_estimate(self):
        for rental in self:
            rental.late_fee_estimate = 0.0
