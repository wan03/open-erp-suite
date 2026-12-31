# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round

PERIOD_SECONDS = {"hour": 3600, "day": 86400}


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

    @api.constrains(
        "rate", "grace_hours", "period", "rounding", "cap_type", "cap_value"
    )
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

    # ------------------------------------------------------------------
    # Where a policy comes from (R67)
    # ------------------------------------------------------------------

    @api.model
    def _rental_late_fee_origin_label(self, origin, categ=None):
        if origin == "product":
            return self.env._("from the product")
        if origin == "category":
            return self.env._(
                "from the category %(category)s", category=categ.name if categ else ""
            )
        if origin == "company":
            return self.env._("from the company")
        return False

    def _rental_late_fee_usable(self, company):
        """A policy set on a product, a category or a company counts only in
        its own company, and while it is active."""
        policy = self.sudo()
        return bool(policy and policy.active and policy.company_id == company)

    # ------------------------------------------------------------------
    # The computation (R70 to R72)
    # ------------------------------------------------------------------

    def _rental_late_fee_periods(self, due_at, moment, tz_name):
        """R70, R71: the lateness in seconds of a return at ``moment`` on a
        rental due at ``due_at`` (naive UTC datetimes), and the number of
        periods it pays."""
        self.ensure_one()
        lateness = int(round((moment - due_at).total_seconds()))
        if lateness <= 0:
            return lateness, 0.0
        grace = int(round(self.grace_hours * 3600))
        if self.grace_mode == "tolerance":
            if lateness <= grace:
                return lateness, 0.0
            counted, start = lateness, due_at
        else:
            counted = lateness - grace
            if counted <= 0:
                return lateness, 0.0
            start = due_at + timedelta(seconds=grace)
        if self.period == "month":
            return lateness, float(self._rental_months_from(start, moment, tz_name))
        unit = PERIOD_SECONDS[self.period]
        if self.rounding == "started":
            return lateness, float(-(-counted // unit))
        return lateness, float_round(
            counted / unit, precision_digits=2, rounding_method="HALF-UP"
        )

    @api.model
    def _rental_months_from(self, start, moment, tz_name):
        """R71: the smallest n >= 1 such that start + n months >= moment,
        months added in the rental zone, always from ``start``."""
        tz = pytz.timezone(tz_name)
        local_start = pytz.utc.localize(start).astimezone(tz).replace(tzinfo=None)
        months = 1
        while True:
            end = (
                tz.localize(local_start + relativedelta(months=months))
                .astimezone(pytz.utc)
                .replace(tzinfo=None)
            )
            if end >= moment:
                return months
            months += 1

    def _rental_late_fee_compute(
        self, due_at, moment, quantity, rental_amount_per_item, tz_name
    ):
        """R70 to R72, in the company's currency. ``rental_amount_per_item``
        is the base of a cap in percent, in the company's currency."""
        self.ensure_one()
        currency = self.currency_id
        lateness, periods = self._rental_late_fee_periods(due_at, moment, tz_name)
        fee = currency.round(periods * self.rate)
        if self.cap_type == "amount":
            cap = currency.round(self.cap_value)
        elif self.cap_type == "percent_rental":
            cap = currency.round(self.cap_value / 100.0 * rental_amount_per_item)
        else:
            cap = None
        cap_applied = cap is not None and currency.compare_amounts(fee, cap) > 0
        if cap_applied:
            fee = cap
        return {
            "lateness": lateness,
            "periods": periods,
            "fee_per_item": fee,
            "cap_per_item": cap or 0.0,
            "cap_applied": cap_applied,
            "amount": fee * quantity,
        }
