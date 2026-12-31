# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    btcpay_test_mode = fields.Boolean(
        string="Made in test mode",
        readonly=True,
        copy=False,
        help="The BTCPay provider was in test mode when this payment was created.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        txs = super().create(vals_list)
        for tx in txs:
            if tx.provider_code == "btcpayserver" and tx.provider_id.state == "test":
                tx.btcpay_test_mode = True
        return txs

    def _btcpay_is_offered(self):
        """R71 (with R9, R17): above the identification amount, the coins are
        offered only to a customer with a full name and a tax id."""
        offered = super()._btcpay_is_offered()
        if not offered:
            return offered
        return not self.provider_id._btcpay_identification_needed(
            self.partner_id, self.amount, self.currency_id
        )
