# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoLog(models.Model):
    """The kinds of event of the conversion engine (spec R66)."""

    _inherit = "account.crypto.log"

    kind = fields.Selection(
        selection_add=[
            ("change_request", "Change request"),
            ("access_check", "Access check"),
            ("ticker", "Ticker"),
            ("quote", "Quote"),
            ("order_sent", "Order sent"),
            ("status", "Order status"),
            ("cancellation", "Cancellation"),
            ("simulated_order", "Simulated order"),
            ("unknown_order", "Unknown order on the exchange"),
            ("refusal", "Refusal by the exchange"),
            ("retry", "Retry by a person"),
        ],
        ondelete={
            "change_request": "cascade",
            "access_check": "cascade",
            "ticker": "cascade",
            "quote": "cascade",
            "order_sent": "cascade",
            "status": "cascade",
            "cancellation": "cascade",
            "simulated_order": "cascade",
            "unknown_order": "cascade",
            "refusal": "cascade",
            "retry": "cascade",
        },
    )
