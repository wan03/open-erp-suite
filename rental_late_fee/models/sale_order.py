# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # R79
    rental_late_fee_warning = fields.Text(compute="_compute_rental_late_fee_warning")

    @api.depends("rental_charge_ids.state")
    def _compute_rental_late_fee_warning(self):
        for order in self:
            order.rental_late_fee_warning = False
