# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Exact arithmetic for the crypto sub-ledger (spec R9, R10).

Quantities are Python integers of atomic units; prices and values are
``decimal.Decimal`` with 28 significant digits.
"""

import re
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation

import pytz

CONTEXT = Context(prec=28)
ATOMIC_RE = re.compile(r"^-?\d+$")
DECIMAL_RE = re.compile(r"^-?\d+(\.\d+)?$")


def to_decimal(value):
    """A Decimal from a str, int, float or Decimal. Floats go through
    their shortest repr, so 0.1 gives Decimal("0.1")."""
    if isinstance(value, Decimal):
        return value
    if value is None or value is False:
        return Decimal(0)
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, int):
        return Decimal(value)
    text = str(value).strip().replace(",", "")
    try:
        return Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"not a number: {value!r}") from error


def is_atomic_text(text):
    return bool(text) and bool(ATOMIC_RE.match(text))


def parse_quantity(text, decimals):
    """Atomic units from a decimal text in coin units ("0.00200000").
    Raises ValueError when the text has more decimals than the coin."""
    text = str(text or "0").strip().replace(",", "")
    if not DECIMAL_RE.match(text):
        raise ValueError(f"not a quantity: {text!r}")
    value = Decimal(text)
    atomic = value.scaleb(decimals, context=CONTEXT)
    if atomic != atomic.to_integral_value():
        raise ValueError(f"too many decimals: {text!r}")
    return int(atomic)


def format_quantity(atomic, decimals):
    """Coin units with exactly the coin's decimals, from atomic units."""
    atomic = int(atomic or 0)
    sign = "-" if atomic < 0 else ""
    digits = str(abs(atomic))
    if not decimals:
        return sign + digits
    digits = digits.rjust(decimals + 1, "0")
    return f"{sign}{digits[:-decimals]}.{digits[-decimals:]}"


def quantity_to_decimal(atomic, decimals):
    return Decimal(int(atomic or 0)).scaleb(-decimals, context=CONTEXT)


def quantize_money(value, currency):
    """Round half-up to the currency's decimals (R10)."""
    step = Decimal(1).scaleb(-currency.decimal_places)
    return to_decimal(value).quantize(step, rounding=ROUND_HALF_UP)


def quantize_atomic(value):
    """Half-up rounding of a Decimal number of atomic units."""
    return int(to_decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def share(total, part, whole, currency):
    """round(total × part / whole) in the currency (R10, R25, R27)."""
    if not whole:
        return Decimal(0)
    return quantize_money(
        CONTEXT.divide(CONTEXT.multiply(to_decimal(total), Decimal(part)), whole),
        currency,
    )


def clean_rate(rate):
    """A float exchange rate as a Decimal with 12 significant digits, so
    1 / (1 / 61) reads 61 and not 61.00000000000001."""
    return Context(prec=12).plus(to_decimal(rate))


def local_datetime(utc_naive, tz_name):
    tz = pytz.timezone(tz_name or "UTC")
    return pytz.utc.localize(utc_naive).astimezone(tz)


def utc_naive(local_naive, tz_name):
    tz = pytz.timezone(tz_name or "UTC")
    return tz.localize(local_naive).astimezone(pytz.utc).replace(tzinfo=None)


def decimal_text(value):
    """A Decimal as plain text, never in scientific notation."""
    return format(to_decimal(value).normalize(), "f")
