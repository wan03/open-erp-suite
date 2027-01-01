# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentRefundWizard(models.TransientModel):
    _inherit = "payment.refund.wizard"

    btcpay_refund_route = fields.Selection(
        related="transaction_id.btcpay_refund_route", string="Refund route"
    )
