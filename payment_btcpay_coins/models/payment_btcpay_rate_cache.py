# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentBtcpayRateCache(models.Model):
    """The last answer of BTCPay for one currency pair of a provider (R5)."""

    _name = "payment.btcpay.rate.cache"
    _description = "BTCPay rate answer"
    _order = "read_at desc, id desc"

    provider_id = fields.Many2one(
        "payment.provider", required=True, ondelete="cascade", index=True
    )
    pair = fields.Char(string="Currency pair", required=True)
    rate = fields.Float(digits=(16, 8))
    error = fields.Char()
    read_at = fields.Datetime(string="Read on", required=True)

    _provider_pair_unique = models.Constraint(
        "UNIQUE(provider_id, pair)", "One answer per provider and currency pair."
    )
