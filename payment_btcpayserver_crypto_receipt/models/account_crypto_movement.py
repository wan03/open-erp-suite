# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
from odoo import fields, models


class AccountCryptoMovement(models.Model):
    _inherit = "account.crypto.movement"

    btcpay_payment_fee = fields.Char(
        string="BTCPay payment fee",
        readonly=True,
        copy=False,
        help="The fee BTCPay reports for the payment, for information: it is not "
        "used in the movement's values.",
    )
