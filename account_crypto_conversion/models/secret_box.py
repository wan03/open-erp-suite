# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Secrets waiting in a change request are encrypted with a key derived
from the database secret until the request is applied, then erased (spec
Data, ``account.crypto.change.request``).

Fernet, from the ``cryptography`` library that Odoo Community already
requires. The key comes from the same database, so this keeps secrets out of
views, exports and logs; it does not protect them from someone who has a full
copy of the database."""

import base64
import hashlib
import json

from cryptography.fernet import Fernet, InvalidToken


def _box(secret):
    digest = hashlib.sha256(("crypto-change-request:" + secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def seal(secret, values):
    """Encrypt a dict of str values; returns text."""
    return _box(secret).encrypt(json.dumps(values).encode()).decode()


def unseal(secret, text):
    try:
        plain = _box(secret).decrypt(text.encode())
    except InvalidToken as error:
        raise ValueError("the sealed secret was altered") from error
    return json.loads(plain.decode())
