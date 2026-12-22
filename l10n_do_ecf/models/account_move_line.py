from odoo import models
from odoo.tools import float_compare


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_do_ecf_computation_key(self):
        """The taxes engine's computation key that Community stores in
        extra_tax_data, e.g. "global_discount,7" for a line added by the sales
        order's discount wizard."""
        self.ensure_one()
        data = self.extra_tax_data
        if not isinstance(data, dict):
            return ""
        return data.get("computation_key") or ""

    def _l10n_do_ecf_is_down_payment(self):
        """R131: a product line with Community's down-payment marker, or with
        `is_downpayment` set (a field of `sale`, read only when it exists)."""
        self.ensure_one()
        if self.display_type != "product":
            return False
        return bool(
            self._l10n_do_ecf_computation_key().startswith("down_payment")
            or ("is_downpayment" in self._fields and self.is_downpayment)
        )

    def _l10n_do_ecf_down_payment_role(self):
        """R131: what a down-payment line is, from the sign of its subtotal in
        the move's own terms: "item" (positive: a deposit being invoiced or
        credited), "deduction" (negative) or "ignored" (0.00). False for any
        other line."""
        self.ensure_one()
        if not self._l10n_do_ecf_is_down_payment():
            return False
        sign = float_compare(
            self.price_subtotal,
            0.0,
            precision_rounding=self.currency_id.rounding or 0.01,
        )
        return {1: "item", -1: "deduction"}.get(sign, "ignored")

    def _l10n_do_ecf_adjustment_kind(self):
        """R104: "discount" or "surcharge" when this product line is a global
        adjustment of the e-CF, else False. Down-payment lines never are
        (R131)."""
        self.ensure_one()
        if self.display_type != "product" or self._l10n_do_ecf_is_down_payment():
            return False
        if self._l10n_do_ecf_computation_key().startswith("global_discount"):
            return "discount"
        kind = self.product_id.l10n_do_ecf_adjustment_kind
        return kind if kind in ("discount", "surcharge") else False

    def _l10n_do_ecf_order_is_services(self):
        """R144.2: True when every order line of this down-payment line is a
        service. The order lines are the lines of every sales order that one
        of its `sale_line_ids` belongs to, except sections and notes,
        down-payment lines, global-discount lines, lines whose product has an
        e-CF adjustment kind and combo lines. False without `sale`, without
        `sale_line_ids` or without any such line."""
        self.ensure_one()
        if "sale_line_ids" not in self._fields:
            return False
        # Classification only: invoicing users may lack access to the orders.
        order_lines = self.sudo().sale_line_ids.order_id.order_line.filtered(
            lambda line: not line.display_type
            and not line.is_downpayment
            and not (
                isinstance(line.extra_tax_data, dict)
                and (line.extra_tax_data.get("computation_key") or "").startswith(
                    "global_discount"
                )
            )
            and line.product_id.l10n_do_ecf_adjustment_kind
            not in ("discount", "surcharge")
            and line.product_id.type != "combo"
        )
        return bool(order_lines) and all(
            line.product_id.type == "service" for line in order_lines
        )
