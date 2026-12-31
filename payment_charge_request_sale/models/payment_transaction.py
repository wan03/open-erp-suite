# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _post_process(self):
        """R87 for orders: a payment that completes an order, whatever its
        origin, cancels the order's charges that nothing was paid on."""
        res = super()._post_process()
        done = self.filtered(
            lambda tx: tx.state == "done" and tx.operation != "validation"
        )
        done.sudo().sale_order_ids._charge_cancel_if_paid()
        return res
