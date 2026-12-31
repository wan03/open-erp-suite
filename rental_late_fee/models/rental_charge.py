# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

ORIGINS = [
    ("product", "From the product"),
    ("category", "From the category"),
    ("company", "From the company"),
]


class RentalCharge(models.Model):
    _inherit = "rental.charge"

    # R74: the details of a late-fee charge
    company_currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", string="Company currency"
    )
    late_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Late-fee policy",
        readonly=True,
        index="btree_not_null",
    )
    late_policy_origin = fields.Selection(ORIGINS, string="Policy found", readonly=True)
    late_policy_categ_id = fields.Many2one(
        "product.category", string="Policy category", readonly=True
    )
    late_policy_origin_label = fields.Char(
        string="Where the policy comes from",
        compute="_compute_late_policy_origin_label",
    )
    late_due_at = fields.Datetime(string="Due moment", readonly=True)
    late_returned_at = fields.Datetime(string="Return moment", readonly=True)
    late_seconds = fields.Integer(string="Lateness (seconds)", readonly=True)
    late_duration = fields.Char(string="Lateness", compute="_compute_late_duration")
    late_grace_hours = fields.Float(
        string="Grace (hours)", digits=(16, 2), readonly=True
    )
    late_grace_mode = fields.Selection(
        [
            ("tolerance", "Tolerance: no fee within the grace"),
            ("deducted", "Deducted from the lateness"),
        ],
        string="Use of the grace",
        readonly=True,
    )
    late_period = fields.Selection(
        [("hour", "Per hour"), ("day", "Per day"), ("month", "Per month")],
        string="Period",
        readonly=True,
    )
    late_periods = fields.Float(string="Periods", digits=(16, 2), readonly=True)
    late_rate = fields.Monetary(
        string="Rate", currency_field="company_currency_id", readonly=True
    )
    late_cap_per_item = fields.Monetary(
        string="Cap per item",
        currency_field="company_currency_id",
        readonly=True,
    )
    late_cap_applied = fields.Boolean(string="Cap applied", readonly=True)
    late_sale_line_id = fields.Many2one(
        "sale.order.line",
        string="Sale of the item",
        readonly=True,
        index="btree_not_null",
        help="The order line that sold the late items.",
    )

    @api.depends("late_policy_origin", "late_policy_categ_id")
    def _compute_late_policy_origin_label(self):
        Policy = self.env["rental.late.fee.policy"]
        for charge in self:
            charge.late_policy_origin_label = Policy._rental_late_fee_origin_label(
                charge.late_policy_origin, charge.late_policy_categ_id
            )

    @api.depends("late_seconds", "late_policy_id")
    def _compute_late_duration(self):
        for charge in self:
            charge.late_duration = (
                self.env["sale.rental"]._rental_late_fee_format_duration(
                    charge.late_seconds
                )
                if charge.late_policy_id
                else False
            )

    # ------------------------------------------------------------------
    # R79: recompute
    # ------------------------------------------------------------------

    def _rental_late_fee_event_moment(self):
        """The moment of the event a late-fee charge was made for."""
        self.ensure_one()
        if self.picking_id:
            return self.picking_id.date_done
        if self.loss_id:
            return self.loss_id.moment
        return self.late_returned_at

    def _rental_late_fee_recompute(self):
        """R79: compute late-fee charges to review again, with the current
        due moment of their rental and the moment of their event. A charge
        whose new amount is 0 is deleted."""
        for charge in self.sudo().filtered(
            lambda c: c.kind == "late" and c.state == "draft" and c.late_policy_id
        ):
            rental = charge.rental_id
            moment = charge._rental_late_fee_event_moment()
            policy = charge.late_policy_id
            values = rental._rental_late_fee_values(moment, charge.quantity, policy)
            if not values or charge.currency_id.is_zero(values["amount"]):
                charge.unlink()
                continue
            vals = rental._rental_late_fee_charge_vals(
                values,
                moment,
                charge.quantity,
                policy,
                charge.late_policy_origin,
                charge.late_policy_categ_id,
            )
            vals.pop("product_id", None)
            vals.update(
                {"amount_computed": values["amount"], "amount": values["amount"]}
            )
            charge.with_context(rental_charge_internal=True).write(vals)
        return True
