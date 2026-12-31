# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    btcpay_refund_task_ids = fields.One2many(
        "payment.btcpay.refund.task",
        "refund_transaction_id",
        string="Crypto refund tasks",
    )
