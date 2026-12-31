# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class RentalLateFeePolicy(models.Model):
    """R65: the rules that turn lateness into an amount."""

    _name = "rental.late.fee.policy"
    _description = "Late-return fee policy"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(default=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    period = fields.Selection(
        [("hour", "Per hour"), ("day", "Per day"), ("month", "Per month")],
        required=True,
        default="day",
    )
    rate = fields.Monetary(
        required=True,
        help="Amount per period and per item, in the company's currency.",
    )
    grace_hours = fields.Float(string="Grace (hours)", digits=(16, 2), default=0.0)
    grace_mode = fields.Selection(
        [
            ("tolerance", "Tolerance: no fee within the grace"),
            ("deducted", "Deducted from the lateness"),
        ],
        string="Use of the grace",
        required=True,
        default="tolerance",
        help="Tolerance: a return within the grace pays nothing, a later one "
        "pays for all of its lateness. Deducted: the grace is subtracted from "
        "the lateness of every return.",
    )
    rounding = fields.Selection(
        [
            ("started", "Each started period counts in full"),
            ("exact", "Exact fraction of periods"),
        ],
        required=True,
        default="started",
        help="Exact: the number of periods is rounded to two decimals. It "
        "cannot be used with monthly periods.",
    )
    cap_type = fields.Selection(
        [
            ("none", "No cap"),
            ("amount", "Amount per item"),
            ("percent_rental", "Percent of the rental amount per item"),
        ],
        string="Cap",
        required=True,
        default="none",
    )
    cap_value = fields.Float(
        string="Cap value",
        digits=(16, 2),
        help="Amount per item in the company's currency, or percent of the "
        "rental amount per item.",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Charge product",
        check_company=True,
        domain=[("type", "=", "service"), ("sale_ok", "=", True)],
        help="Product of the invoice lines of the charges. Empty: the company's "
        "product for late-return charges.",
    )

    @api.constrains("rate", "grace_hours", "period", "rounding", "cap_type", "cap_value")
    def _check_rental_late_fee_policy(self):
        for policy in self:
            if policy.currency_id.compare_amounts(policy.rate, 0.0) <= 0:
                raise ValidationError(self.env._("The rate must be above 0."))
            if policy.grace_hours < 0:
                raise ValidationError(self.env._("The grace cannot be negative."))
            if policy.period == "month" and policy.rounding == "exact":
                raise ValidationError(
                    self.env._(
                        "Exact fractions of periods cannot be used with monthly "
                        "periods."
                    )
                )
            if policy.cap_type != "none" and policy.cap_value <= 0:
                raise ValidationError(
                    self.env._("Give a cap value above 0, or choose no cap.")
                )
            if policy.cap_type == "percent_rental" and policy.cap_value > 1000:
                raise ValidationError(
                    self.env._("A cap in percent cannot be above 1000.")
                )
