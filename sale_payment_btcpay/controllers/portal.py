# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R14, R101, R102: the sale portal's payment pages for BTCPay coins."""

from odoo import http
from odoo.http import request

from odoo.addons.sale.controllers import portal as sale_portal


class BTCPaySaleCustomerPortal(sale_portal.CustomerPortal):
    @http.route()
    def portal_order_page(
        self,
        order_id,
        report_type=None,
        access_token=None,
        message=False,
        download=False,
        payment_amount=None,
        amount_selection=None,
        **kw,
    ):
        """R102: while a crypto payment of the order is being confirmed, a
        payment link's amount does not bring the pay button back. Access to
        the order is still checked by Community."""
        if payment_amount:
            order_sudo = request.env["sale.order"].sudo().browse(order_id).exists()
            if order_sudo and order_sudo._btcpay_confirming_transactions():
                payment_amount = None
        return super().portal_order_page(
            order_id,
            report_type=report_type,
            access_token=access_token,
            message=message,
            download=download,
            payment_amount=payment_amount,
            amount_selection=amount_selection,
            **kw,
        )

    @http.route()
    def portal_quote_accept(
        self, order_id, access_token=None, name=None, signature=None
    ):
        """R48: signing a quotation whose crypto payment is still being
        confirmed must not confirm it as if nothing had to be paid."""
        request.update_context(btcpay_ignore_confirming=True)
        return super().portal_quote_accept(
            order_id, access_token=access_token, name=name, signature=signature
        )

    def _get_payment_values(
        self, order_sudo, is_down_payment=False, payment_amount=None, **kwargs
    ):
        """R14, R101: the coins of the order's place, for the amount the form
        asks for (R6)."""
        Tx = request.env["payment.transaction"]
        request.update_context(
            btcpay_place=Tx._btcpay_place_for(sale_orders=order_sudo),
            btcpay_amount=order_sudo._btcpay_amount_to_pay(
                is_down_payment=is_down_payment, payment_amount=payment_amount
            ),
        )
        return super()._get_payment_values(
            order_sudo,
            is_down_payment=is_down_payment,
            payment_amount=payment_amount,
            **kwargs,
        )
