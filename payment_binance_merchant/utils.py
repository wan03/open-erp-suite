# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Binance Pay helpers that need no database: signing, JSON and text rules."""

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import string
import unicodedata
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import load_pem_public_key

Q8 = Decimal("0.00000001")
NONCE_LENGTH = 32
TRADE_NO_LENGTH = 32


class BinanceUnreachable(Exception):
    """Binance could not be reached: network error or timeout."""


def make_nonce():
    """R32: 32 random ASCII letters from a cryptographic random source."""
    return "".join(secrets.choice(string.ascii_letters) for _i in range(NONCE_LENGTH))


def signed_payload(timestamp, nonce, body):
    """Return the bytes Binance signs: timestamp, nonce and body, each followed by
    a line feed (Appendix A.2, A.7)."""
    if isinstance(body, str):
        body = body.encode()
    return b"%s\n%s\n%s\n" % (str(timestamp).encode(), nonce.encode(), body)


def sign_request(secret, timestamp, nonce, body):
    """R32: upper-case hex HMAC-SHA512 of the payload, keyed with the secret."""
    digest = hmac.new(
        secret.encode(), signed_payload(timestamp, nonce, body), hashlib.sha512
    )
    return digest.hexdigest().upper()


def verify_webhook_signature(public_pem, timestamp, nonce, body, signature):
    """R52: check an RSA PKCS#1 v1.5 SHA-256 signature (Base64) over the payload.

    Return False for any malformed input rather than raising.
    """
    if not (public_pem and timestamp and nonce and signature):
        return False
    try:
        raw_signature = base64.b64decode(signature, validate=True)
    except (binascii.Error, ValueError):
        return False
    try:
        key = load_pem_public_key(
            public_pem.encode() if isinstance(public_pem, str) else public_pem
        )
    except (ValueError, TypeError, UnsupportedAlgorithm):
        return False
    if not isinstance(key, rsa.RSAPublicKey):
        return False
    try:
        key.verify(
            raw_signature,
            signed_payload(timestamp, nonce, body),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except (InvalidSignature, ValueError):
        return False
    return True


def dumps(value):
    """R32: compact JSON, UTF-8 characters kept as they are.

    Decimals are written as JSON numbers with exactly their own decimals, so
    ``Decimal("1180.00")`` gives ``1180.00``. Key order is kept.
    """
    if isinstance(value, dict):
        members = ",".join(
            f"{json.dumps(str(key), ensure_ascii=False)}:{dumps(item)}"
            for key, item in value.items()
        )
        return "{" + members + "}"
    if isinstance(value, list | tuple):
        return "[" + ",".join(dumps(item) for item in value) + "]"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        raise TypeError("Binance amounts must be Decimal, not float")
    return json.dumps(value, ensure_ascii=False)


def loads(text):
    """R56: parse JSON with decimals as Decimal, never as binary floats."""
    if isinstance(text, bytes):
        text = text.decode()
    return json.loads(text, parse_float=Decimal)


def to_decimal(value):
    """Return ``value`` as a Decimal, or None if it is empty or not a number."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, float):
        value = repr(value)
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def round8(value, rounding=ROUND_HALF_UP):
    """Round a Decimal to 8 places (half-up unless told otherwise)."""
    return value.quantize(Q8, rounding=rounding)


def round8_down(value):
    return round8(value, rounding=ROUND_DOWN)


def format8(value, currency):
    """Format an amount and its currency as in M14: ``19.18699187 USDT``."""
    amount = to_decimal(value)
    shown = "?" if amount is None else str(round8(amount))
    return f"{shown} {currency or '?'}"


def clean_text(text, limit):
    """R31: remove backslashes, double quotes, control characters and characters
    outside the Basic Multilingual Plane, then truncate to ``limit``."""
    kept = [
        char
        for char in (text or "")
        if char not in '\\"'
        and ord(char) <= 0xFFFF
        and unicodedata.category(char) != "Cc"
    ]
    return "".join(kept)[:limit]


def trade_number(prefix, reference, record_id):
    """R30: prefix, the reference's ASCII letters and digits (truncated), the
    letter Z and the record id."""
    suffix = str(record_id)
    room = TRADE_NO_LENGTH - len(prefix) - 1 - len(suffix)
    alnum = re.sub(r"[^A-Za-z0-9]", "", reference or "")
    return f"{prefix}{alnum[: max(room, 0)]}Z{suffix}"
