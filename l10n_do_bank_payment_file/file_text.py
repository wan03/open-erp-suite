# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Text that goes into Dominican bank files (spec section G).

Every bank format of this module uses these functions, so that the same input
always gives the same field (R41). Nothing here depends on a particular bank
(R52)."""

import re
import unicodedata

from odoo.tools.float_utils import float_repr

_SEPARATORS = re.compile(r"[-/_\s]")
_NOT_ALLOWED = re.compile(r"[^A-Z0-9 ]")
_SPACES = re.compile(r" +")
_NOT_ALNUM = re.compile(r"[^A-Za-z0-9]")
_NOT_DIGIT = re.compile(r"[^0-9]")
_EMAIL = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
EMAIL_MAX_LENGTH = 50
PHONE_LENGTH = 10


def normalize_text(value, length):
    """R42: names and descriptions. Accents dropped (NFKD), upper case,
    ``-``, ``/``, ``_`` (and any other white space) as spaces, every other
    character but A-Z, 0-9 and space removed, spaces collapsed and trimmed,
    cut to ``length`` and trimmed again."""
    if not value:
        return ""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.upper()
    text = _SEPARATORS.sub(" ", text)
    text = _NOT_ALLOWED.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    return text[:length].rstrip()


def normalize_identification(value):
    """R43: a tax ID with only its letters and digits, in upper case."""
    if not value:
        return ""
    return _NOT_ALNUM.sub("", value).upper()


def normalize_email(value):
    """R45: the email when it has a plain shape and at most 50 characters,
    otherwise an empty string."""
    email = (value or "").strip()
    if len(email) <= EMAIL_MAX_LENGTH and _EMAIL.match(email):
        return email
    return ""


def normalize_phone(value):
    """R46: the phone's digits, without the country code 1 of an 11-digit
    number, when exactly 10 digits remain; otherwise an empty string."""
    digits = _NOT_DIGIT.sub("", value or "")
    if len(digits) == PHONE_LENGTH + 1 and digits.startswith("1"):
        digits = digits[1:]
    return digits if len(digits) == PHONE_LENGTH else ""


def amount_to_cents(amount, currency):
    """R38: an amount as a whole number of cents (hundredths), rounded with the
    currency's rounding and converted through its decimal text, so that binary
    floating point never loses a cent."""
    return int(float_repr(currency.round(amount), 2).replace(".", ""))
