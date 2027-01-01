# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R14, R101: the shop's payment step offers the coins of the place «Tienda en
línea» for the amount of the cart. The shop calls the sale portal's payment
values directly, so the context is set here."""

from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale


class BTCPayWebsiteSale(WebsiteSale):
    def _get_shop_payment_values(self, order, **kwargs):
        Tx = request.env["payment.transaction"]
        request.update_context(
            btcpay_place=Tx._btcpay_place_for(sale_orders=order.sudo()),
            btcpay_amount=order.sudo()._btcpay_amount_to_pay(),
        )
        return super()._get_shop_payment_values(order, **kwargs)
