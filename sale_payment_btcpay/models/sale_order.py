# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _btcpay_confirming_transactions(self):
        """R102: the crypto payments of these orders that BTCPay received and
        that the network is still confirming."""
        return self.sudo().transaction_ids.filtered(
            lambda tx: tx.provider_code == "btcpayserver"
            and tx.state == "pending"
            and tx.operation not in ("refund", "validation")
        )

    def _has_to_be_paid(self):
        """R102: an order whose crypto payment is being confirmed is not to be
        paid again. The context key ``btcpay_ignore_confirming`` gives
        Community's answer, for the places where "not to be paid" would
        confirm the order."""
        to_be_paid = super()._has_to_be_paid()
        if (
            to_be_paid
            and not self.env.context.get("btcpay_ignore_confirming")
            and self._btcpay_confirming_transactions()
        ):
            return False
        return to_be_paid

    def _btcpay_amount_to_pay(self, is_down_payment=False, payment_amount=None):
        """The amount the payment form of the order asks for, as Community's
        sale portal computes it (``CustomerPortal._get_payment_values``). Used
        for the coins' minimum and maximum (R6) on the order's pages."""
        self.ensure_one()
        if is_down_payment:
            if payment_amount and payment_amount < self.amount_total:
                return payment_amount
            return self._get_prepayment_required_amount()
        if self.state == "sale":
            return payment_amount or self.amount_total
        return self.currency_id.round(self.amount_total - self.amount_paid)

    def _btcpay_staff_lang(self):
        self.ensure_one()
        return (
            self.user_id.lang
            or self.company_id.partner_id.lang
            or self.env.lang
            or "en_US"
        )

    def _action_cancel(self):
        """R103: cancelling an order whose crypto payment is being confirmed
        goes on, with a note for the staff. R58 handles the payment if it is
        confirmed later."""
        confirming = {order: order._btcpay_confirming_transactions() for order in self}
        res = super()._action_cancel()
        for order, txs in confirming.items():
            if not txs or order.state != "cancel":
                continue
            staff = order.with_context(lang=order._btcpay_staff_lang())
            order.sudo().message_post(
                body=staff.env._(
                    "This order has a crypto payment being confirmed "
                    "(%(reference)s). If it is confirmed, a review will be created "
                    "to refund or apply it.",
                    reference=", ".join(txs.mapped("reference")),
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        return res
