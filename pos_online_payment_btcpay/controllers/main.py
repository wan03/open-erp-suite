# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""The customer's pages of a point of sale online payment (R110, R111)."""

from urllib.parse import parse_qs, urlsplit

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from odoo.tools import consteq

from odoo.addons.pos_online_payment.controllers.payment_portal import PaymentPortal


class PosOnlinePaymentBTCPay(PaymentPortal):
    def _btcpay_set_pos_page_context(self, pos_order_id, access_token):
        """R110, R14: the place and the amount of the pay page, from the
        order, for the coins offered on it. Nothing is set for a wrong token:
        Community refuses the page then."""
        order = request.env["pos.order"].sudo().browse(pos_order_id).exists()
        if not (
            order
            and access_token
            and order.access_token
            and consteq(order.access_token, access_token)
        ):
            return
        Tx = request.env["payment.transaction"]
        request.update_context(
            btcpay_place=Tx._btcpay_place_for(pos_orders=order),
            btcpay_amount=self._get_amount_to_pay(order),
        )

    @http.route()
    def pos_order_pay(self, pos_order_id, access_token=None, exit_route=None):
        self._btcpay_set_pos_page_context(pos_order_id, access_token)
        return super().pos_order_pay(
            pos_order_id, access_token=access_token, exit_route=exit_route
        )

    @http.route()
    def pos_order_pay_transaction(self, pos_order_id, access_token=None, **kwargs):
        self._btcpay_set_pos_page_context(pos_order_id, access_token)
        return super().pos_order_pay_transaction(
            pos_order_id, access_token=access_token, **kwargs
        )

    @http.route()
    def pos_order_pay_confirmation(
        self, pos_order_id, tx_id=None, access_token=None, exit_route=None, **kwargs
    ):
        """R111: while the network confirms a BTCPay payment, the customer's
        phone shows a page that waits and reloads itself, instead of
        Community's error page.

        Community's method is called whenever it can answer (not for a
        deleted or cancelled order): for a payment that is not done it only
        builds its error page, and other modules that extend this
        route (the self-order kiosk's status, R113) must run whatever the order
        in which Odoo combines the controllers.

        R115, as decided on issue #290: when the payment arrived for an order
        that cannot take it (gone, cancelled, already paid, or in a session
        that is not open), the phone says that the payment arrived and to
        speak to the staff, instead of a finished purchase."""
        gone_tx = self._btcpay_transaction_of_closed_order(
            pos_order_id, tx_id, access_token
        )
        if gone_tx:
            # Community refuses the page of a deleted or cancelled order.
            return self._btcpay_render_orphan(gone_tx, exit_route)
        tx_sudo = self._btcpay_pending_transaction(pos_order_id, tx_id, access_token)
        response = super().pos_order_pay_confirmation(
            pos_order_id,
            tx_id=tx_id,
            access_token=access_token,
            exit_route=exit_route,
            **kwargs,
        )
        orphan_tx = self._btcpay_orphan_transaction(pos_order_id, tx_id, access_token)
        if orphan_tx:
            return self._btcpay_render_orphan(orphan_tx, exit_route)
        if not tx_sudo:
            return response
        if tx_sudo._btcpay_orphan_reason():
            # Paid while the network confirms, but the order was paid
            # otherwise or its session closed meanwhile.
            return self._btcpay_render_orphan(tx_sudo, exit_route)
        order_sudo = tx_sudo.pos_order_id
        return self._render_btcpay_waiting(
            {
                "tx": tx_sudo,
                "pos_order_id": order_sudo.id,
                "order_reference": order_sudo.pos_reference,
                "tx_reference": tx_sudo.reference,
                "amount": tx_sudo.amount,
                "currency": tx_sudo.currency_id,
                "exit_route": exit_route,
                "status_message": tx_sudo.with_context(
                    lang=request.env.lang
                )._btcpay_customer_message(),
            }
        )

    def _btcpay_pending_transaction(self, pos_order_id, tx_id, access_token):
        """The BTCPay transaction of the page, if the network is confirming
        it; else None, and Community answers as usual."""
        tx_id = self._cast_as_int(tx_id)
        if not tx_id or not pos_order_id:
            return None
        try:
            order_sudo = self._check_order_access(pos_order_id, access_token)
        except (AccessError, ValidationError):
            return None
        tx_sudo = request.env["payment.transaction"].sudo().browse(tx_id).exists()
        if (
            tx_sudo
            and tx_sudo.pos_order_id == order_sudo
            and tx_sudo.provider_code == "btcpayserver"
            and tx_sudo.state == "pending"
        ):
            return tx_sudo
        return None

    # === PAYMENTS WITHOUT AN OPEN ORDER (R115, issue #290) === #

    def _btcpay_transaction_of_closed_order(self, pos_order_id, tx_id, access_token):
        """The BTCPay payment of the page when its order was deleted or
        cancelled, Community then refusing the page; else None.

        The order's access token cannot be checked against a deleted order:
        it is checked against the landing link the transaction was given
        when it was created (Community's `_get_landing_route`), which holds
        the order id, the token and the transaction id."""
        tx_id = self._cast_as_int(tx_id)
        if not tx_id or not pos_order_id or not access_token:
            return None
        order = request.env["pos.order"].sudo().browse(pos_order_id).exists()
        if order and order.state != "cancel":
            return None
        tx_sudo = request.env["payment.transaction"].sudo().browse(tx_id).exists()
        if not (
            tx_sudo
            and tx_sudo._btcpay_is_counter_payment()
            and tx_sudo.state in ("pending", "authorized", "done")
            and tx_sudo.pos_order_id == order
            and self._btcpay_landing_matches(tx_sudo, pos_order_id, tx_id, access_token)
        ):
            return None
        return tx_sudo

    @staticmethod
    def _btcpay_landing_matches(tx_sudo, pos_order_id, tx_id, access_token):
        landing = urlsplit(tx_sudo.landing_route or "")
        if landing.path != f"/pos/pay/confirmation/{pos_order_id}":
            return False
        params = parse_qs(landing.query)
        token = (params.get("access_token") or [""])[0]
        return (
            bool(token)
            and consteq(token, access_token)
            and (params.get("tx_id") or [""])[0] == str(tx_id)
        )

    def _btcpay_orphan_transaction(self, pos_order_id, tx_id, access_token):
        """The BTCPay payment of the page if it was confirmed but not added
        to its order, which then has an `orphan` review; else None."""
        tx_id = self._cast_as_int(tx_id)
        if not tx_id or not pos_order_id:
            return None
        try:
            order_sudo = self._check_order_access(pos_order_id, access_token)
        except (AccessError, ValidationError):
            return None
        tx_sudo = request.env["payment.transaction"].sudo().browse(tx_id).exists()
        if (
            tx_sudo
            and tx_sudo.pos_order_id == order_sudo
            and tx_sudo._btcpay_is_counter_payment()
            and tx_sudo.state in ("authorized", "done")
            and not tx_sudo.payment_id.pos_order_id
            and tx_sudo.btcpay_review_ids.filtered(lambda r: r.kind == "orphan")
        ):
            return tx_sudo
        return None

    def _btcpay_render_orphan(self, tx_sudo, exit_route):
        """The payment arrived; the customer speaks to the staff. A payment
        already confirmed gets its `orphan` review here if it has none yet
        (Community adds payments to orders from this page too)."""
        if tx_sudo.state in ("authorized", "done"):
            tx_sudo._process_pos_online_payment()
        order_sudo = tx_sudo.pos_order_id
        return request.render(
            "pos_online_payment_btcpay.pay_orphan",
            {
                "tx": tx_sudo,
                "order_reference": order_sudo.pos_reference,
                "tx_reference": tx_sudo.reference,
                "amount": tx_sudo.amount,
                "currency": tx_sudo.currency_id,
                "exit_route": exit_route,
            },
        )

    def _render_btcpay_waiting(self, rendering_context):
        return request.render(
            "pos_online_payment_btcpay.pay_waiting", rendering_context
        )
