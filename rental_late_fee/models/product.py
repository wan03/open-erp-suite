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

    def _rental_late_fee_policy(self, company):
        """R67: (policy, origin, category) of this rented item in
        ``company``: the product's own policy, else its category's or the
        nearest parent category's, else the company's default."""
        self.ensure_one()
        Policy = self.env["rental.late.fee.policy"]
        own = self.with_company(company).rental_late_fee_policy_id
        if own._rental_late_fee_usable(company):
            return own, "product", self.env["product.category"]
        categ = self.categ_id
        while categ:
            policy = categ.with_company(company).rental_late_fee_policy_id
            if policy._rental_late_fee_usable(company):
                return policy, "category", categ
            categ = categ.parent_id
        default = company.rental_late_fee_policy_id
        if default._rental_late_fee_usable(company):
            return default, "company", self.env["product.category"]
        return Policy, False, self.env["product.category"]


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
