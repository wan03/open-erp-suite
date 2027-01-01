# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R81, R86: address and transaction id rules of the coins whose refunds are
sent by hand, written from the coins' published formats.

``check_address(rule, address, test_mode)`` answers one of:

- ``"ok"``: the address follows the rule;
- ``"unchecked"``: the rule cannot check the address (Liquid, or a coin without
  a rule); the form asks staff to confirm it with the customer;
- ``"testnet"``: a Monero address of a test network while not in test mode;
- ``"invalid"``.
"""

import hashlib
import re

from .keccak import keccak256

BITCOIN_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
# Monero uses the same 58 characters, encoded in blocks of 8 bytes.
MONERO_ALPHABET = BITCOIN_ALPHABET
_MONERO_FULL_BLOCK = 8
_MONERO_FULL_ENCODED = 11
# Encoded length of a block of n bytes, n = 0..8.
_MONERO_ENCODED_SIZES = [0, 2, 3, 5, 6, 7, 9, 10, 11]

# Network bytes (R81): main address, subaddress, integrated address.
MONERO_MAIN = {18: 69, 42: 69, 19: 77}
# Stagenet and testnet bytes, refused unless in test mode: those of the spec,
# and 25, stagenet's integrated address (issue #288, question 2).
MONERO_TEST = {24: 69, 36: 69, 53: 69, 63: 69, 25: 77, 54: 77}

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_EVM_TXID = re.compile(r"^0x[0-9a-f]{64}$")
_EVM_ADDRESS = re.compile(r"^0x[0-9a-fA-F]{40}$")
_LIQUID = re.compile(r"^[0-9A-Za-z]{20,120}$")
_ANY_ADDRESS = re.compile(r"^\S{14,2000}$")


# === Monero === #


def _monero_decode_block(block, size):
    value = 0
    for char in block:
        digit = MONERO_ALPHABET.find(char)
        if digit < 0:
            raise ValueError("not a base58 character")
        value = value * 58 + digit
    if value >= 1 << (8 * size):
        raise ValueError("block overflow")
    return value.to_bytes(size, "big")


def monero_base58_decode(text):
    """Decode Monero's block-wise Base58 (blocks of 11 characters, 8 bytes)."""
    full, rest = divmod(len(text), _MONERO_FULL_ENCODED)
    if rest not in _MONERO_ENCODED_SIZES:
        raise ValueError("bad length")
    out = b""
    for i in range(full):
        block = text[i * _MONERO_FULL_ENCODED : (i + 1) * _MONERO_FULL_ENCODED]
        out += _monero_decode_block(block, _MONERO_FULL_BLOCK)
    if rest:
        out += _monero_decode_block(
            text[full * _MONERO_FULL_ENCODED :], _MONERO_ENCODED_SIZES.index(rest)
        )
    return out


def _check_monero(address, test_mode):
    if len(address) not in (95, 106):
        return "invalid"
    try:
        raw = monero_base58_decode(address)
    except ValueError:
        return "invalid"
    if keccak256(raw[:-4])[:4] != raw[-4:]:
        return "invalid"
    network = raw[0]
    if MONERO_MAIN.get(network) == len(raw):
        return "ok"
    if MONERO_TEST.get(network) == len(raw):
        return "ok" if test_mode else "testnet"
    return "invalid"


# === Tron === #


def bitcoin_base58_decode(text):
    value = 0
    for char in text:
        digit = BITCOIN_ALPHABET.find(char)
        if digit < 0:
            raise ValueError("not a base58 character")
        value = value * 58 + digit
    body = value.to_bytes((value.bit_length() + 7) // 8, "big") if value else b""
    leading = len(text) - len(text.lstrip(BITCOIN_ALPHABET[0]))
    return b"\x00" * leading + body


def _check_tron(address):
    if len(address) != 34 or not address.startswith("T"):
        return "invalid"
    try:
        raw = bitcoin_base58_decode(address)
    except ValueError:
        return "invalid"
    if len(raw) != 25 or raw[0] != 0x41:
        return "invalid"
    payload, checksum = raw[:-4], raw[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != checksum:
        return "invalid"
    return "ok"


# === Ethereum, Polygon, BNB Smart Chain === #


def _check_evm(address):
    if not _EVM_ADDRESS.match(address):
        return "invalid"
    letters = [c for c in address[2:] if c.isalpha()]
    if all(c.islower() for c in letters) or all(c.isupper() for c in letters):
        return "ok"
    # EIP-55: a letter is upper case when the matching nibble of the
    # Keccak-256 of the lower-case address is 8 or more.
    lower = address[2:].lower()
    digest = keccak256(lower.encode()).hex()[:40]
    for char, nibble in zip(address[2:], digest, strict=True):
        if char.isalpha() and char.isupper() != (int(nibble, 16) >= 8):
            return "invalid"
    return "ok"


# === entry points === #


def check_address(rule, address, test_mode=False):
    """R81: check ``address`` against the coin's ``rule``."""
    address = (address or "").strip()
    if not address:
        return "invalid"
    if rule == "monero":
        return _check_monero(address, test_mode)
    if rule == "tron":
        return _check_tron(address)
    if rule == "evm":
        return _check_evm(address)
    if rule == "liquid":
        return "unchecked" if _LIQUID.match(address) else "invalid"
    # A coin without a published rule (Bitcoin, when BTCPay could not send).
    return "unchecked" if _ANY_ADDRESS.match(address) else "invalid"


def normalize_txid(txid):
    return (txid or "").strip().lower()


def check_txid(rule, txid):
    """R86: a network transaction id of the coin's form. Ethereum, Polygon and
    BNB Smart Chain: ``0x`` and 64 hexadecimal characters; the others (Monero,
    Tron, Liquid, Bitcoin): 64 hexadecimal characters."""
    txid = normalize_txid(txid)
    if rule == "evm":
        return bool(_EVM_TXID.match(txid))
    return bool(_HEX64.match(txid))


def check_tx_key(key):
    """R86: a Monero transaction key, 64 hexadecimal characters."""
    return bool(_HEX64.match(normalize_txid(key)))


def mask_address(address):
    """R82: the first 6 and last 6 characters, the middle hidden."""
    address = (address or "").strip()
    if len(address) <= 12:
        return address
    return f"{address[:6]}…{address[-6:]}"
