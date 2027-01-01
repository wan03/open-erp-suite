# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # A company-dependent field cannot be a Monetary one: a float in the
    # currency of the company (R21), shown with that currency.
    rental_replacement_value = fields.Float(
        string="Replacement value",
        company_dependent=True,
        digits="Product Price",
        help="Value of a rented item, in the company's currency: the default "
        "amount charged when it is lost.",
    )
