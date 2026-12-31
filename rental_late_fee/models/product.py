# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # R67, R4
    rental_late_fee_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Late-fee policy",
        company_dependent=True,
        help="Late-return fee policy of this rented item, in the current "
        "company. Empty: the policy of its category, else the company's.",
    )


class ProductCategory(models.Model):
    _inherit = "product.category"

    # R67, R4
    rental_late_fee_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Late-fee policy",
        company_dependent=True,
        help="Late-return fee policy of the rented items of this category and "
        "of its sub-categories, in the current company, unless a product or a "
        "nearer category has one.",
    )
