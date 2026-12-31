# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import float_is_zero
from odoo.tools.misc import formatLang


class SaleRental(models.Model):
    _inherit = "sale.rental"

    late_fee_currency_id = fields.Many2one(
        "res.currency", related="start_order_id.currency_id", string="Currency"
    )
    # R67
    late_fee_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Late-fee policy",
        compute="_compute_late_fee_policy",
    )
    late_fee_policy_origin = fields.Char(
        string="Policy found", compute="_compute_late_fee_policy"
    )
    # R76: not stored
    late_fee_estimate = fields.Monetary(
        string="Estimated charge to date",
        currency_field="late_fee_currency_id",
        compute="_compute_late_fee_estimate",
        help="The late-return charge of the items still out if they came back now.",
    )

    @api.depends("rented_product_id", "company_id")
    def _compute_late_fee_policy(self):
        Policy = self.env["rental.late.fee.policy"]
        for rental in self:
            policy, origin, categ = rental._rental_late_fee_policy()
            rental.late_fee_policy_id = policy
            rental.late_fee_policy_origin = Policy._rental_late_fee_origin_label(
                origin, categ
            )

    @api.depends("due_at", "qty_pending")
    def _compute_late_fee_estimate(self):
        now = fields.Datetime.now()
        for rental in self:
            values = (
                rental._rental_late_fee_values(now, rental.qty_pending)
                if rental.qty_pending > 0
                else None
            )
            rental.late_fee_estimate = values["amount"] if values else 0.0

    # ------------------------------------------------------------------
    # The fee of a rental (R67, R70 to R72, R8)
    # ------------------------------------------------------------------

    def _rental_late_fee_policy(self):
        """R67: (policy, origin, category) of this rental, from its rented
        item (not the rental service)."""
        self.ensure_one()
        product = self.rented_product_id.product_tmpl_id
        if not product or not self.company_id:
            return (
                self.env["rental.late.fee.policy"],
                False,
                self.env["product.category"],
            )
        return product._rental_late_fee_policy(self.company_id)

    def _rental_late_fee_amount_per_item(self):
        """R72: (untaxed subtotal of the start line + those of the confirmed
        extension lines) / rental quantity, in the order's currency."""
        self.ensure_one()
        lines = self.start_order_line_id | self.extension_order_line_ids.filtered(
            lambda line: line.state == "sale"
        )
        total = sum(lines.mapped("price_subtotal"))
        return total / self.rental_qty if self.rental_qty else 0.0

    def _rental_late_fee_values(self, moment, quantity, policy=None, date=None):
        """R70 to R72 and R8: the fee of ``quantity`` items back at
        ``moment``, with its details. The amount is in the order's currency,
        rounded half up. None when no policy applies."""
        self.ensure_one()
        if policy is None:
            policy = self._rental_late_fee_policy()[0]
        if not policy or not self.due_at or not moment:
            return None
        policy = policy.sudo()
        company = self.company_id
        currency = self.late_fee_currency_id or company.currency_id
        date = date or fields.Date.context_today(self)
        per_item = currency._convert(
            self._rental_late_fee_amount_per_item(), company.currency_id, company, date
        )
        values = policy._rental_late_fee_compute(
            self.due_at, moment, quantity, per_item, company._rental_tz_name()
        )
        values["amount"] = currency.round(
            company.currency_id._convert(
                values["amount"], currency, company, date, round=False
            )
        )
        return values

    def _rental_late_fee_charge_vals(
        self, values, moment, quantity, policy, origin, categ
    ):
        """R74: what a late-fee charge stores and shows."""
        self.ensure_one()
        policy = policy.sudo()
        vals = {
            "description": self._rental_late_fee_description(
                values, moment, quantity, policy
            ),
            "details": self._rental_late_fee_details(
                values, moment, quantity, policy, origin, categ
            ),
            "late_policy_id": policy.id,
            "late_policy_origin": origin,
            "late_policy_categ_id": categ.id if categ else False,
            "late_due_at": self.due_at,
            "late_returned_at": moment,
            "late_seconds": values["lateness"],
            "late_grace_hours": policy.grace_hours,
            "late_grace_mode": policy.grace_mode,
            "late_period": policy.period,
            "late_periods": values["periods"],
            "late_rate": policy.rate,
            "late_cap_per_item": values["cap_per_item"],
            "late_cap_applied": values["cap_applied"],
        }
        if policy.product_id:
            # R65: the policy's own charge product
            vals["product_id"] = policy.product_id.id
        return vals

    def _rental_late_fee_format_number(self, value):
        if float_is_zero(value - round(value), precision_digits=6):
            return str(int(round(value)))
        return formatLang(self.env, value, digits=2)

    @api.model
    def _rental_late_fee_format_duration(self, seconds):
        seconds = max(int(seconds or 0), 0)
        return f"{seconds // 3600} h {seconds % 3600 // 60} min"

    def _rental_late_fee_units(self):
        return {
            "hour": self.env._("hour(s)"),
            "day": self.env._("day(s)"),
            "month": self.env._("month(s)"),
        }

    def _rental_late_fee_description(self, values, moment, quantity, policy):
        """R74: the label of the invoice line, in the customer's language."""
        self.ensure_one()
        lang = self.start_order_id.partner_id.lang or self.env.lang
        rental = self.with_context(lang=lang)
        return rental.env._(
            "Late return charge — %(product)s: %(qty)s item(s), %(periods)s "
            "%(unit)s late (due %(due)s, returned %(returned)s)",
            product=rental.rented_product_id.display_name,
            qty=rental._rental_format_qty(quantity),
            periods=rental._rental_late_fee_format_number(values["periods"]),
            unit=rental._rental_late_fee_units()[policy.period],
            due=rental._rental_format_moment(self.due_at),
            returned=rental._rental_format_moment(moment),
        )

    def _rental_late_fee_details(self, values, moment, quantity, policy, origin, categ):
        """R74: every step of the computation, as text."""
        self.ensure_one()
        company_currency = self.company_id.currency_id
        currency = self.late_fee_currency_id or company_currency
        modes = dict(policy._fields["grace_mode"]._description_selection(self.env))
        if policy.cap_type == "none":
            cap = self.env._("No cap")
        elif values["cap_applied"]:
            cap = self.env._(
                "%(cap)s per item, applied",
                cap=formatLang(
                    self.env, values["cap_per_item"], currency_obj=company_currency
                ),
            )
        else:
            cap = self.env._(
                "%(cap)s per item, not applied",
                cap=formatLang(
                    self.env, values["cap_per_item"], currency_obj=company_currency
                ),
            )
        origin_label = self.env["rental.late.fee.policy"]._rental_late_fee_origin_label(
            origin, categ
        )
        lines = [
            self.env._(
                "Policy: %(policy)s (%(origin)s)",
                policy=policy.name,
                origin=origin_label,
            ),
            self.env._(
                "Due moment: %(moment)s", moment=self._rental_format_moment(self.due_at)
            ),
            self.env._(
                "Return moment: %(moment)s", moment=self._rental_format_moment(moment)
            ),
            self.env._(
                "Lateness: %(lateness)s",
                lateness=self._rental_late_fee_format_duration(values["lateness"]),
            ),
            self.env._(
                "Grace: %(hours)s hour(s), %(mode)s",
                hours=self._rental_late_fee_format_number(policy.grace_hours),
                mode=modes[policy.grace_mode],
            ),
            self.env._(
                "Periods: %(periods)s %(unit)s",
                periods=self._rental_late_fee_format_number(values["periods"]),
                unit=self._rental_late_fee_units()[policy.period],
            ),
            self.env._(
                "Rate: %(rate)s per period and item",
                rate=formatLang(self.env, policy.rate, currency_obj=company_currency),
            ),
            self.env._("Items: %(qty)s", qty=self._rental_format_qty(quantity)),
            self.env._("Cap: %(cap)s", cap=cap),
            self.env._(
                "Amount: %(amount)s",
                amount=formatLang(self.env, values["amount"], currency_obj=currency),
            ),
        ]
        return "\n".join(lines)

    def _rental_late_fee_create(self, quantity, moment, extra_vals=None):
        """R75: one late-fee charge for ``quantity`` items back (or lost, or
        sold) at ``moment``. Nothing when no fee is due. R77: created waived
        when the return wizard says so."""
        self.ensure_one()
        Charge = self.env["rental.charge"]
        if not quantity or quantity <= 0:
            return Charge
        policy, origin, categ = self._rental_late_fee_policy()
        values = self._rental_late_fee_values(moment, quantity, policy)
        currency = self.late_fee_currency_id or self.company_id.currency_id
        if not values or currency.is_zero(values["amount"]):
            return Charge
        vals = self._rental_late_fee_charge_vals(
            values, moment, quantity, policy, origin, categ
        )
        vals.update(extra_vals or {})
        description = vals.pop("description")
        charge = Charge._rental_create_charge(
            self, "late", quantity, values["amount"], description, extra_vals=vals
        )
        reason = self.env.context.get("rental_late_fee_waive_reason")
        if charge and reason:
            charge._rental_waive("full", "other", reason)
        return charge

    # ------------------------------------------------------------------
    # rental_return's extension points
    # ------------------------------------------------------------------

    def _rental_return_estimate_late_fee(self, moment, quantity):
        """R14, R76: the fee of the items on a wizard line. None when no
        policy applies to the rental: there is nothing to estimate, and the
        wizard hides the column when no line has a policy."""
        res = super()._rental_return_estimate_late_fee(moment, quantity)
        values = self._rental_late_fee_values(moment, quantity)
        return values["amount"] if values else res

    def _rental_return_on_return_event(self, picking, quantity, moment):
        """R11, R75: one late-fee charge per rental and return transfer."""
        charges = super()._rental_return_on_return_event(picking, quantity, moment)
        return charges | self._rental_late_fee_create(
            quantity, moment, {"picking_id": picking.id}
        )

    def _rental_return_on_loss(self, loss):
        """R20 step 4, R75: late fees for lost items run until the
        declaration."""
        charges = super()._rental_return_on_loss(loss)
        return charges | self._rental_late_fee_create(
            loss.quantity, loss.moment, {"loss_id": loss.id}
        )

    def _rental_late_charges(self):
        return self.sudo().charge_ids.filtered(lambda c: c.kind == "late")

    def _rental_return_on_due_moment_change(self):
        """R79: the late-fee charges still to review follow the new due
        moment."""
        res = super()._rental_return_on_due_moment_change()
        for rental in self:
            rental._rental_late_charges().filtered(
                lambda c: c.state == "draft"
            )._rental_late_fee_recompute()
        return res

    def _rental_return_on_event_moment_change(self, picking):
        """R11, R79: the late-fee charge of a corrected return event is
        computed again; an event that had none gets one if it is now
        late."""
        res = super()._rental_return_on_event_moment_change(picking)
        events = picking._rental_return_events()
        for rental in self:
            charges = rental._rental_late_charges().filtered(
                lambda c, p=picking: c.picking_id == p
            )
            if charges:
                charges.filtered(
                    lambda c: c.state == "draft"
                )._rental_late_fee_recompute()
            elif events.get(rental):
                rental.sudo()._rental_late_fee_create(
                    events[rental], picking.date_done, {"picking_id": picking.id}
                )
        return res

    def _rental_reminder_extra_body(self):
        """R76: the estimated charge in after-due reminders, when the company
        asks for it."""
        body = super()._rental_reminder_extra_body()
        if not self.company_id.rental_reminder_show_estimate:
            return body
        values = self._rental_late_fee_values(fields.Datetime.now(), self.qty_pending)
        currency = self.late_fee_currency_id or self.company_id.currency_id
        if not values or currency.is_zero(values["amount"]):
            return body
        return body + Markup("<p>%s</p>") % self.env._(
            "Estimated late-return charge to date: %(amount)s. It follows the "
            "terms of your order and is charged when the items come back.",
            amount=formatLang(self.env, values["amount"], currency_obj=currency),
        )
