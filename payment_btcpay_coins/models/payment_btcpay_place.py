# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentBtcpayPlace(models.Model):
    """Where a payment starts (spec R13)."""

    _name = "payment.btcpay.place"
    _description = "Crypto payment place"
    _order = "sequence, id"

    code = fields.Char(required=True, readonly=True)
    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)

    _code_unique = models.Constraint("UNIQUE(code)", "Each place code is unique.")
