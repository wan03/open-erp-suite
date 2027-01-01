# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    @api.model
    def _btcpay_place_for(
        self, invoices=None, sale_orders=None, pos_orders=None, is_donation=False
    ):
        """R16, R101: a sale order with a website was sold in the shop, also
        when it is paid later from the portal. A point of sale order still
        comes first."""
        if not pos_orders and sale_orders and sale_orders[:1].sudo().website_id:
            return "shop"
        return super()._btcpay_place_for(
            invoices=invoices,
            sale_orders=sale_orders,
            pos_orders=pos_orders,
            is_donation=is_donation,
        )
