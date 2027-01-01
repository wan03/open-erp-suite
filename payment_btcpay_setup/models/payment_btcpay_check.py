# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models

CHECKS = [
    ("C1", "BTCPay address"),
    ("C2", "Server reachable"),
    ("C3", "API key"),
    ("C4", "Permissions"),
    ("C5", "Store"),
    ("C6", "Server version and nodes"),
    ("C7", "Webhook"),
    ("C8", "This database can be reached"),
    ("C9", "Coins on the store"),
    ("C10", "Exchange rates"),
    ("C11", "Store settings"),
    ("C12", "Legal and tax choices"),
]
RESULTS = [
    ("ok", "Passed"),
    ("warning", "Warning"),
    ("error", "Error"),
    ("skipped", "Not checked"),
]


class PaymentBtcpayCheck(models.Model):
    """One result of the last connection test of a BTCPay provider (R96)."""

    _name = "payment.btcpay.check"
    _description = "BTCPay connection test result"
    _order = "provider_id, sequence, id"

    provider_id = fields.Many2one(
        "payment.provider", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer()
    check = fields.Selection(CHECKS, required=True)
    result = fields.Selection(RESULTS, required=True)
    message = fields.Text()
