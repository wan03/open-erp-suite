# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo.http import request

from odoo.addons.payment_btcpay_coins.controllers.main import BTCPayCoinsController


class BTCPayRefundController(BTCPayCoinsController):
    @classmethod
    def _btcpay_process_payout_webhook(cls, provider, data):
        """R80: an activity when BTCPay cancels the payout of a pending
        refund. R88: the payouts of a review's refund close the review."""
        pull_payment = data.get("pullPaymentId")
        payout_state = data.get("payoutState") or ""
        if not isinstance(pull_payment, str) or not pull_payment:
            return super()._btcpay_process_payout_webhook(provider, data)
        Tx = request.env["payment.transaction"].sudo()
        pending = Tx.search(
            [
                ("provider_id", "=", provider.id),
                ("operation", "=", "refund"),
                ("provider_reference", "=", pull_payment),
                ("state", "=", "pending"),
            ]
        )
        super()._btcpay_process_payout_webhook(provider, data)
        if payout_state == "Cancelled" and pending:
            Tx._btcpay_payout_cancelled(
                pending.filtered(lambda t: t.state == "pending")
            )
        reviews = (
            request.env["payment.btcpay.review"]
            .sudo()
            .search(
                [
                    ("provider_id", "=", provider.id),
                    ("btcpay_refund_pull_payment_id", "=", pull_payment),
                ]
            )
        )
        reviews._btcpay_payout_update(payout_state, data.get("payoutId"))
