# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    rental_damaged_location_id = fields.Many2one(
        "stock.location",
        string="Damaged rental items",
        check_company=True,
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]",
        help="Damaged items returned are moved here, so that they are not "
        "rented out again by mistake.",
    )
