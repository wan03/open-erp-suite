# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Kraken's Spot REST protocol, as the spec describes it (section H.5):
the signature of private calls (R69), the error strings and their R55 codes
(R70) and the only paths the connector may call (R71)."""

import base64
import hashlib
import hmac

BASE_URL = "https://api.kraken.com"
TIMEOUT = 15
USER_AGENT = "open-erp-suite account_crypto_conversion_kraken/19.0"

# R71: exactly these; none of them moves funds out of the account
ALLOWED_PATHS = frozenset(
    {
        "/0/public/Assets",
        "/0/public/AssetPairs",
        "/0/public/Ticker",
        "/0/private/GetApiKeyInfo",
        "/0/private/Balance",
        "/0/private/TradeVolume",
        "/0/private/AddOrder",
        "/0/private/QueryOrders",
        "/0/private/OpenOrders",
        "/0/private/ClosedOrders",
        "/0/private/QueryTrades",
        "/0/private/CancelOrder",
        "/0/private/Ledgers",
    }
)

# R70: first matching prefix wins. Codes that R55 calls retryable (nonce,
# rate_limit, unavailable, unknown) mean the request may have been
# processed: an order is then never sent again, only looked up. The others
# prove that Kraken refused the request.
ERROR_CODES = (
    ("EAPI:Invalid key", "auth"),
    ("EAPI:Invalid signature", "auth"),
    ("EGeneral:Permission denied", "permission"),
    ("EAPI:Invalid nonce", "nonce"),
    ("EOrder:Insufficient funds", "insufficient_funds"),
    ("EOrder:Order minimum not met", "min_size"),
    ("EOrder:Cost minimum not met", "min_size"),
    ("EAPI:Rate limit exceeded", "rate_limit"),
    ("EOrder:Rate limit exceeded", "rate_limit"),
    ("EService: Throttled", "rate_limit"),
    ("EService:Throttled", "rate_limit"),
    ("EGeneral:Temporary lockout", "rate_limit"),
    ("EGeneral:Invalid arguments", "invalid"),
    ("EQuery:Unknown asset pair", "invalid"),
    ("EService:Unavailable", "unavailable"),
    ("EService:Busy", "unavailable"),
)

# R71, _crypto_check_access: any of these can move funds or prepare it
WITHDRAW_PERMISSIONS = (
    "withdraw-funds",
    "add-withdraw-address",
    "update-withdraw-address",
    "earn-funds",
)
TRADE_PERMISSION = "modify-trades"
READ_PERMISSIONS = (
    "query-funds",
    "query-open-trades",
    "query-closed-trades",
    "query-ledger",
)

# R71, _crypto_markets
PAIR_STATUS = {
    "online": "online",
    "limit_only": "online",
    "cancel_only": "offline",
    "post_only": "offline",
    "reduce_only": "offline",
}

# R71, _crypto_movements
LEDGER_KINDS = {
    "trade": "trade",
    "deposit": "deposit",
    "withdrawal": "withdrawal",
    "transfer": "transfer",
}

# R74
CLIENT_REF_MAX = 18


def kraken_sign(secret, path, nonce, body):
    """``API-Sign`` of a private call (R69): base64 of HMAC-SHA512, keyed
    with the base64-decoded secret, of the URI path followed by the raw
    SHA-256 digest of the nonce (decimal text) and the exact encoded body."""
    digest = hashlib.sha256((str(nonce) + body).encode()).digest()
    mac = hmac.new(
        base64.b64decode(secret, validate=True), path.encode() + digest, hashlib.sha512
    )
    return base64.b64encode(mac.digest()).decode()


def kraken_error_code(error):
    """The R55 code of one Kraken error string (R70)."""
    for prefix, code in ERROR_CODES:
        if error.startswith(prefix):
            return code
    return "unknown"


def our_code(kraken_code):
    """Our coin or currency code for a Kraken asset's altname or display
    code: Kraken calls Bitcoin XBT (R71)."""
    return "BTC" if kraken_code in ("XBT", "BTC") else kraken_code


def kraken_code(code):
    """Kraken's altname for our coin or currency code (R71)."""
    return "XBT" if code == "BTC" else code
