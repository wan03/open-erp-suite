# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # R65
    fsm_day_material_ok = fields.Boolean(
        string="Used in field service",
        help="Technicians can record this product as material used on a field "
        "service order from their phone.",
    )
