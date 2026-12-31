# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The one error connectors raise (spec R55)."""

from odoo.exceptions import UserError

CODES = (
    "auth",
    "permission",
    "nonce",
    "insufficient_funds",
    "min_size",
    "rate_limit",
    "invalid",
    "unavailable",
    "unknown",
)
RETRYABLE = {"nonce", "rate_limit", "unavailable", "unknown"}


class CryptoConnectorError(UserError):
    """``CryptoConnectorError(code, message, retryable)`` (R55).

    The message is the exchange's error text; callers pass it through
    ``account.crypto.exchange.account._crypto_scrub`` so that it never
    carries a key or a signature (R63)."""

    def __init__(self, code, message, retryable=None):
        if code not in CODES:
            code = "unknown"
        self.code = code
        self.retryable = code in RETRYABLE if retryable is None else bool(retryable)
        super().__init__(message)

    @property
    def message(self):
        return self.args[0] if self.args else ""
