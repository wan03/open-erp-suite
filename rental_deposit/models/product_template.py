# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

DEPOSIT_TYPES = [
    ("none", "No deposit"),
    ("fixed", "Fixed amount per item"),
    ("percent_rental", "Percent of the rental"),
    ("percent_value", "Percent of the replacement value"),
]


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # R86: company-dependent (R4)
    rental_deposit_type = fields.Selection(
        DEPOSIT_TYPES,
        string="Deposit",
        company_dependent=True,
        help="Security deposit asked when this item is rented: none, an "
        "amount per item, a percent of the rental line's untaxed subtotal, or "
        "a percent of the item's replacement value.",
    )
    rental_deposit_value = fields.Float(
        string="Deposit value",
        company_dependent=True,
        digits="Product Price",
        help="An amount in the company's currency, or a percent.",
    )

    @api.constrains("rental_deposit_type", "rental_deposit_value")
    def _check_rental_deposit_value(self):
        for template in self:
            kind = template.rental_deposit_type or "none"
            if kind == "none":
                continue
            value = template.rental_deposit_value
            if value <= 0:
                raise ValidationError(
                    self.env._(
                        "The deposit value of %(product)s must be above 0.",
                        product=template.display_name,
                    )
                )
            if kind != "fixed" and value > 1000:
                raise ValidationError(
                    self.env._(
                        "The deposit percent of %(product)s cannot be above 1000.",
                        product=template.display_name,
                    )
                )
