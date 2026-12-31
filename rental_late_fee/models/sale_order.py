# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.tools.misc import formatLang


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # R79
    rental_late_fee_warning = fields.Text(
        string="Late-fee warning", compute="_compute_rental_late_fee_warning"
    )

    @api.depends(
        "rental_charge_ids.state",
        "rental_charge_ids.late_due_at",
        "rental_charge_ids.rental_id.due_at",
    )
    def _compute_rental_late_fee_warning(self):
        for order in self:
            stale = order.rental_charge_ids.filtered(
                lambda c: c.kind == "late"
                and c.state in ("confirmed", "invoiced")
                and c.late_due_at
                and c.rental_id.due_at
                and c.late_due_at != c.rental_id.due_at
            )
            if not stale:
                order.rental_late_fee_warning = False
                continue
            lines = "\n".join(
                f"- {charge.description}: "
                + formatLang(self.env, charge.amount, currency_obj=charge.currency_id)
                for charge in stale.sorted("id")
            )
            order.rental_late_fee_warning = self.env._(
                "These late-return charges were computed with an earlier due "
                "moment. They are confirmed or invoiced, so they were not "
                "computed again; waive them or credit their invoice if needed:\n"
                "%(charges)s",
                charges=lines,
            )

    # ------------------------------------------------------------------
    # R73, R75: items sold while late
    # ------------------------------------------------------------------

    def action_confirm(self):
        sell_lines = self.order_line.filtered("sell_rental_id")
        pending = {line: line.sell_rental_id.sudo().qty_pending for line in sell_lines}
        res = super().action_confirm()
        for line in sell_lines:
            rental = line.sell_rental_id.sudo()
            product = rental.rented_product_id
            qty = min(
                line.product_uom_id._compute_quantity(
                    line.product_uom_qty, product.uom_id
                ),
                pending[line],
            )
            if qty > 0:
                rental._rental_late_fee_create(
                    qty, line.order_id.date_order, {"late_sale_line_id": line.id}
                )
        return res

    # ------------------------------------------------------------------
    # R78: the policies in the terms of the order
    # ------------------------------------------------------------------

    def _rental_late_fee_terms(self):
        self.ensure_one()
        company = self.company_id
        units = {
            "hour": self.env._("hour"),
            "day": self.env._("day"),
            "month": self.env._("month"),
        }
        due_time = super()._rental_terms_placeholders()["cutoff"]
        Rental = self.env["sale.rental"]
        items = []
        seen = set()
        for line in self.order_line.filtered(
            lambda line: line.rental_type == "new_rental"
            and line.product_id.rented_product_id
        ):
            product = line.product_id.rented_product_id
            policy = product.product_tmpl_id._rental_late_fee_policy(company)[0].sudo()
            if not policy or product in seen:
                continue
            seen.add(product)
            grace = ""
            if policy.grace_hours:
                grace = self.env._(
                    ", with %(hours)s hour(s) of grace",
                    hours=Rental._rental_late_fee_format_number(policy.grace_hours),
                )
            cap = ""
            if policy.cap_type == "amount":
                cap_amount = formatLang(
                    self.env, policy.cap_value, currency_obj=company.currency_id
                )
            elif policy.cap_type == "percent_rental":
                per_item = (
                    line.price_subtotal / line.rental_qty if line.rental_qty else 0.0
                )
                cap_amount = formatLang(
                    self.env,
                    self.currency_id.round(policy.cap_value / 100.0 * per_item),
                    currency_obj=self.currency_id,
                )
            else:
                cap_amount = False
            if cap_amount:
                cap = self.env._(", up to %(cap)s per item", cap=cap_amount)
            items.append(
                self.env._(
                    "%(product)s: %(rate)s per %(unit)s and item from "
                    "%(due_time)s of the end date%(grace)s%(cap)s",
                    product=product.display_name,
                    rate=formatLang(
                        self.env, policy.rate, currency_obj=company.currency_id
                    ),
                    unit=units[policy.period],
                    due_time=due_time,
                    grace=grace,
                    cap=cap,
                )
            )
        return "; ".join(items)

    def _rental_terms_placeholders(self):
        res = super()._rental_terms_placeholders()
        terms = self._rental_late_fee_terms()
        if terms:
            res["late_fees"] = terms
        return res
