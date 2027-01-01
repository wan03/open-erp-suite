# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.payment.logging import get_payment_logger

_logger = get_payment_logger(
    __name__,
    sensitive_keys=[
        "apiKey",
        "secret",
        "btcpay_api_key",
        "btcpay_webhook_secret",
        "Authorization",
    ],
)


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    @api.model_create_multi
    def create(self, vals_list):
        """R102: no new payment of an order while one of its crypto payments
        is being confirmed, whatever the page it starts from."""
        records = super().create(vals_list)
        for tx in records:
            if not tx._btcpay_is_new_payment_of_orders():
                continue
            if tx.sale_order_ids._btcpay_confirming_transactions() - tx:
                raise ValidationError(
                    tx.env._("This order has a crypto payment being confirmed.")
                )
        return records

    def _btcpay_is_new_payment_of_orders(self):
        """Whether this transaction is a customer's new payment of sale orders,
        as opposed to a refund, a saved-method check, a child transaction or a
        payment credited by a review (R52)."""
        self.ensure_one()
        return bool(
            self.sale_order_ids
            and self.operation not in ("refund", "validation")
            and not self.source_transaction_id
            and not self.btcpay_credited_review_id
        )

    def _check_amount_and_confirm_order(self):
        """R58: when a crypto payment is done but its order cannot be
        confirmed (the order was changed in a way that blocks confirmation, an
        event has no seat left...), the payment is still booked and a review
        «Documento cerrado o ya pagado» tells the staff."""
        btcpay = self.filtered(lambda tx: tx.provider_code == "btcpayserver")
        confirmed = super(
            PaymentTransaction, self - btcpay
        )._check_amount_and_confirm_order()
        for tx in btcpay:
            try:
                with self.env.cr.savepoint():
                    confirmed |= super(
                        PaymentTransaction, tx
                    )._check_amount_and_confirm_order()
            except (UserError, ValidationError) as error:
                _logger.info(
                    "BTCPay: the order of transaction %s could not be confirmed",
                    tx.reference,
                )
                staff = tx.with_context(lang=tx._btcpay_staff_lang())
                tx._btcpay_open_review(
                    "document_closed",
                    message=staff.env._(
                        "The order could not be confirmed: %(reason)s",
                        reason=error.args[0] if error.args else "",
                    ),
                )
        return confirmed
