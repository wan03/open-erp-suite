# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale


class WebsiteSaleContract(WebsiteSale):
    def _check_cart(self, order_sudo):
        """R41: a visitor who is not signed in and whose cart holds a contract
        product signs in (or up) before checkout, whatever the website's
        customer-account setting, and comes back to checkout."""
        if redirection := super()._check_cart(order_sudo):
            return redirection
        if request.env.user._is_public() and order_sudo._website_contract_lines():
            return request.redirect("/web/login?redirect=/shop/checkout")
        return None
