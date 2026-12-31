# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Secrets waiting in a change request are encrypted with a key derived
from the database secret until the request is applied, then erased (spec
Data, ``account.crypto.change.request``).

Only the standard library is used (R3): a keystream of HMAC-SHA256 blocks
in counter mode, and an HMAC-SHA256 tag over the nonce and the cipher text
(encrypt-then-MAC)."""

import base64
import hashlib
import hmac
import json
import os


def _keys(secret):
    master = hashlib.sha256(("crypto-change-request:" + secret).encode()).digest()
    enc = hmac.new(master, b"encrypt", hashlib.sha256).digest()
    mac = hmac.new(master, b"authenticate", hashlib.sha256).digest()
    return enc, mac


def _stream(key, nonce, length):
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hmac.new(
            key, nonce + counter.to_bytes(8, "big"), hashlib.sha256
        ).digest()
        counter += 1
    return bytes(out[:length])


def seal(secret, values):
    """Encrypt a dict of str values; returns base64 text."""
    enc, mac = _keys(secret)
    plain = json.dumps(values).encode()
    nonce = os.urandom(16)
    cipher = bytes(
        a ^ b for a, b in zip(plain, _stream(enc, nonce, len(plain)), strict=False)
    )
    tag = hmac.new(mac, nonce + cipher, hashlib.sha256).digest()
    return base64.b64encode(nonce + tag + cipher).decode()


def unseal(secret, text):
    enc, mac = _keys(secret)
    raw = base64.b64decode(text)
    nonce, tag, cipher = raw[:16], raw[16:48], raw[48:]
    expected = hmac.new(mac, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("the sealed secret was altered")
    plain = bytes(
        a ^ b for a, b in zip(cipher, _stream(enc, nonce, len(cipher)), strict=False)
    )
    return json.loads(plain.decode())
