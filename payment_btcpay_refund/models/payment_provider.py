# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import models

from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    GreenfieldClient,
)


class RefundClient(GreenfieldClient):
    """R80: the client of a refund, which offers BTCPay only the payout
    method of the coin the customer used instead of every payout method of
    the store (the base reads the store's methods to build ``payoutMethods``).
    """

    def __init__(self, *args, payout_methods=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.payout_methods = list(payout_methods)

    def get_store_payment_methods(self):
        return [
            {"paymentMethodId": method, "enabled": True}
            for method in self.payout_methods
        ]


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    def _btcpay_client(self):
        payout_methods = self.env.context.get("btcpay_refund_payout_methods")
        if payout_methods is None:
            return super()._btcpay_client()
        self.ensure_one()
        return RefundClient(
            host=self.btcpay_location,
            api_key=self.btcpay_api_key,
            store_id=self.btcpay_store_id,
            payout_methods=payout_methods,
        )

    def _btcpay_test_mode(self):
        """R81: addresses of test networks are accepted in test mode only."""
        self.ensure_one()
        return self.state == "test"
