# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import models


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _btcpay_last_transaction(self):
        """The latest BTCPay payment attempt of this order."""
        self.ensure_one()
        return (
            self.env["payment.transaction"]
            .sudo()
            .search(
                [
                    ("pos_order_id", "=", self.id),
                    ("provider_id.code", "=", "btcpayserver"),
                    ("operation", "not in", ("refund", "validation")),
                ],
                order="id desc",
                limit=1,
            )
        )

    def get_and_set_online_payments_data(self, next_online_payment_amount=False):
        """R112, R114: what the till's waiting popup says about the latest
        crypto payment attempt of the order (`btcpay_notice`)."""
        res = super().get_and_set_online_payments_data(next_online_payment_amount)
        if "paid_order" in res or res.get("deleted"):
            return res
        tx = self._btcpay_last_transaction()
        notice = tx and tx.with_context(lang=self.env.lang)._btcpay_till_notice()
        if notice:
            res["btcpay_notice"] = notice
        return res
