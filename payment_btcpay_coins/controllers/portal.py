# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R14: the place and the amount of the payment pages of `payment` and
`account_payment`, computed on the server from the documents of the page."""

from odoo import http
from odoo.http import request

from odoo.addons.account_payment.controllers import payment as account_payment
from odoo.addons.account_payment.controllers import portal as account_portal


def _set_page_context(place, amount):
    request.update_context(btcpay_place=place, btcpay_amount=amount)


class BTCPayCoinsPaymentPortal(account_payment.PaymentPortal):
    @http.route()
    def payment_pay(self, *args, amount=None, **kwargs):
        Tx = request.env["payment.transaction"]
        place = Tx._btcpay_place_from_page(kwargs)
        _set_page_context(place, self._cast_as_float(amount))
        return super().payment_pay(*args, amount=amount, **kwargs)


class BTCPayCoinsPortalAccount(account_portal.PortalAccount):
    def _invoice_get_page_view_values(self, invoice, access_token, **kwargs):
        Tx = request.env["payment.transaction"]
        amount = (
            self._cast_as_float(kwargs.get("amount")) if kwargs.get("amount") else None
        )
        _set_page_context(
            Tx._btcpay_place_for(invoices=invoice.sudo()),
            amount or invoice.amount_residual,
        )
        return super()._invoice_get_page_view_values(invoice, access_token, **kwargs)

    def _overdue_invoices_get_page_view_values(self, overdue_invoices, **kwargs):
        if overdue_invoices:
            Tx = request.env["payment.transaction"]
            _set_page_context(
                Tx._btcpay_place_for(invoices=overdue_invoices.sudo()),
                sum(overdue_invoices.mapped("amount_residual")),
            )
        return super()._overdue_invoices_get_page_view_values(
            overdue_invoices, **kwargs
        )
