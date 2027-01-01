# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, models

COUNTER_PLACES = ("pos", "self_order")
# Field `source` of `pos.order`, from `pos_self_order`, for orders of the
# self-order app (on the customer's phone, or on a kiosk).
SELF_ORDER_SOURCES = ("mobile", "kiosk")
# The states that the till and the self-order kiosk are told about (R112-R114).
TILL_STATES = ("pending", "cancel", "error")


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    # === PLACES (R110, R16) === #

    @api.model
    def _btcpay_place_for(
        self, invoices=None, sale_orders=None, pos_orders=None, is_donation=False
    ):
        """R16, first rule: `self_order` for an order of the self-order app,
        else `pos`."""
        if pos_orders:
            orders = pos_orders.sudo()
            if "source" in orders._fields and any(
                order.source in SELF_ORDER_SOURCES for order in orders
            ):
                return "self_order"
            return "pos"
        return super()._btcpay_place_for(
            invoices=invoices,
            sale_orders=sale_orders,
            pos_orders=pos_orders,
            is_donation=is_donation,
        )

    def _btcpay_is_counter_payment(self):
        """A BTCPay payment of a point of sale order, even of one that was
        deleted since (R115: the place stays on the transaction)."""
        self.ensure_one()
        return self.provider_code == "btcpayserver" and bool(
            self.pos_order_id or self.btcpay_place_id.code in COUNTER_PLACES
        )

    @api.model_create_multi
    def create(self, vals_list):
        """R52, R115: a transaction credited from a review of a point of sale
        payment is for the same order and keeps the place, so that it is added
        to the order, or reviewed as an orphan."""
        Review = self.env["payment.btcpay.review"].sudo()
        for vals in vals_list:
            review_id = vals.get("btcpay_credited_review_id")
            if review_id and not vals.get("pos_order_id"):
                order = Review.browse(review_id).transaction_id.pos_order_id
                if order:
                    vals["pos_order_id"] = order.id
        txs = super().create(vals_list)
        for tx in txs.filtered("btcpay_credited_review_id"):
            place = tx.btcpay_credited_review_id.transaction_id.btcpay_place_id
            if place.code in COUNTER_PLACES:
                tx.btcpay_place_id = place
        return txs

    # === THE TILL AND THE KIOSK (R112-R114) === #

    def _apply_updates(self, payment_data):
        """R112-R114: tell the till (and the self-order kiosk) when a BTCPay
        payment of an order is pending, cancelled or in error. Community
        tells them itself when it is done."""
        previous = self.state
        res = super()._apply_updates(payment_data)
        if (
            self.provider_code == "btcpayserver"
            and self.pos_order_id
            and self.state != previous
            and self.state in TILL_STATES
        ):
            self._btcpay_notify_pos()
        return res

    def _btcpay_notify_pos(self):
        """The bus notification Community sends to the till when a payment is
        done, with the state as a flag. Like Community's, it carries nothing
        sensitive: the till asks the server what happened."""
        self.ensure_one()
        order = self.pos_order_id.sudo()
        if not order.config_id:
            return
        order.config_id._notify(
            "ONLINE_PAYMENTS_NOTIFICATION", {"id": order.id, "btcpay_state": self.state}
        )
        if (
            self.state == "pending"
            and "source" in order._fields
            and order.source in SELF_ORDER_SOURCES
            and hasattr(order, "_send_notification_online_payment_status")
        ):
            # R113: with `pos_online_payment_self_order`, the kiosk shows the
            # payment as in progress.
            order._send_notification_online_payment_status("progress")

    def _btcpay_till_notice(self):
        """What the till's waiting popup says about this payment (R112, R114),
        in the language of the environment (the cashier's)."""
        self.ensure_one()
        env = self.env
        if self.state == "pending":
            return env._(
                "The customer paid in %(coin)s; waiting for the network to confirm.",
                coin=self._btcpay_coin_label(),
            )
        received = self.currency_id.compare_amounts(self.btcpay_paid_amount, 0.0) > 0
        if self.state == "cancel" and not received:
            return env._("The crypto payment expired without receiving any money.")
        kinds = set(self.sudo().btcpay_review_ids.mapped("kind"))
        if self.state == "cancel" and "underpaid" in kinds:
            # The texts of the transaction's own messages (R34, R35, R38).
            return env._(
                "Incomplete payment: received %(received)s of %(total)s.",
                received=self._btcpay_format(self.btcpay_paid_amount),
                total=self._btcpay_format(self.amount),
            )
        if self.state == "cancel" and "late" in kinds:
            return env._("The payment arrived after the time to pay.")
        if self.state == "error":
            return env._("The payment was not confirmed on the network.")
        return False

    # === PAYMENTS WITHOUT AN OPEN ORDER (R115) === #

    def _process_pos_online_payment(self):
        """R115: a BTCPay payment whose order is gone, cancelled, already paid
        or in a session that is not open is not added to the order; it gets
        an `orphan` review instead. Community adds the others."""
        regular = self.browse()
        for tx in self:
            if (
                tx._btcpay_is_counter_payment()
                and tx.state in ("authorized", "done")
                and not tx.payment_id.pos_order_id
            ):
                reason = tx._btcpay_orphan_reason()
                if reason:
                    tx._btcpay_open_orphan_review(reason)
                    continue
            regular |= tx
        return super(PaymentTransaction, regular)._process_pos_online_payment()

    def _btcpay_orphan_reason(self):
        """Why the order cannot take this payment, in the staff's language,
        or False when it can."""
        self.ensure_one()
        env = self.with_context(lang=self._btcpay_staff_lang()).env
        order = self.pos_order_id.sudo()
        if not order:
            return env._("the order was deleted")
        if order.state == "cancel":
            return env._("the order is cancelled")
        if order.state != "draft" or (
            order.currency_id.compare_amounts(order.get_amount_unpaid(), 0.0) <= 0
        ):
            return env._("the order was already paid")
        if order.session_id.state != "opened":
            return env._("the session of the point of sale is not open")
        return False

    def _btcpay_open_orphan_review(self, reason):
        """One `orphan` review per transaction, even after it was closed: the
        confirmation page asks again each time it is opened."""
        self.ensure_one()
        if self.sudo().btcpay_review_ids.filtered(lambda r: r.kind == "orphan"):
            return
        env = self.with_context(lang=self._btcpay_staff_lang()).env
        self._btcpay_open_review(
            "orphan",
            message=env._(
                "Payment without an open order in the point of sale (%(reason)s).",
                reason=reason,
            ),
        )
