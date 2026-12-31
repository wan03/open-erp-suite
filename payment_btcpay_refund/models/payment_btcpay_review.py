# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentBtcpayReview(models.Model):
    _inherit = "payment.btcpay.review"

    btcpay_refund_pull_payment_id = fields.Char(
        string="BTCPay refund", readonly=True, copy=False
    )
    btcpay_refund_link = fields.Char(
        string="Refund claim link", readonly=True, copy=False
    )
    btcpay_refund_route = fields.Selection(
        related="transaction_id.btcpay_refund_route", string="Refund route"
    )
    btcpay_refund_amount = fields.Monetary(
        string="Amount to return", compute="_compute_btcpay_refund_amount"
    )
    btcpay_refund_task_ids = fields.One2many(
        "payment.btcpay.refund.task", "review_id", string="Crypto refunds"
    )

    def _compute_btcpay_refund_amount(self):
        for review in self:
            review.btcpay_refund_amount = (
                review.amount_difference
                if review.kind == "overpaid"
                else review.amount_received
            )

    def action_btcpay_refund(self):
        return True
