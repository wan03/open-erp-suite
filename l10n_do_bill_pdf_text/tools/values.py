"""Value types (spec R18): how a value is checked, stored and shown.

Values are stored as text in a canonical form: digits for an RNC, the
normalised fiscal number, yyyy-mm-dd for a date, a decimal with two places for
an amount, an ISO code for a currency, goods or services for the kind.
"""

import re
from datetime import date

from . import textrules

FISCAL_SHAPE = re.compile(r"^(?:[APQ]\d{18}|B\d{10}|E\d{12})$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
SIGNATURE_RE = re.compile(r"^(\d{2})-(\d{2})-(\d{4}) (\d{2}):(\d{2}):(\d{2})$")


def key_type(key, fixed_types):
    if key.startswith(("taxable_", "itbis_")):
        return "amount"
    return fixed_types.get(key, "text")


def _refuse(text):
    raise ValueError(text)


def _parse_rnc(text):
    digits = "".join(ch for ch in text if ch.isdigit())
    if len(digits) not in (9, 11) or re.search(r"[^\d\s-]", text):
        _refuse(text)
    return digits


def _parse_ncf(text):
    number = re.sub(r"[\s-]", "", text).upper()
    if not FISCAL_SHAPE.match(number):
        _refuse(text)
    return number


def _parse_date(text):
    found = textrules.parse_date_text(text)
    if not found:
        _refuse(text)
    return found.isoformat()


def _parse_amount(text):
    number = textrules.parse_amount_text(text)
    if number is None:
        _refuse(text)
    return f"{number:.2f}"


def _parse_currency(text):
    code = text.upper()
    if not CURRENCY_RE.match(code):
        _refuse(text)
    return code


def _parse_kind(text):
    lowered = text.lower()
    if lowered in ("goods", "bienes"):
        return "goods"
    if lowered in ("services", "servicios"):
        return "services"
    return _refuse(text)


def _parse_datetime(text):
    if not SIGNATURE_RE.match(text):
        _refuse(text)
    return text


def _parse_code(text):
    if len(text) != 6 or " " in text:
        _refuse(text)
    return text


PARSERS = {
    "rnc": _parse_rnc,
    "ncf": _parse_ncf,
    "date": _parse_date,
    "amount": _parse_amount,
    "currency": _parse_currency,
    "kind": _parse_kind,
    "datetime": _parse_datetime,
    "code": _parse_code,
}


def parse(kind, text):
    """A person's input as the canonical text of its type, or False when it is
    empty. Raises ValueError when the input is not a value of the type."""
    text = (text or "").strip()
    if not text:
        return False
    parser = PARSERS.get(kind)
    return parser(text) if parser else text


def to_python(kind, value):
    """The canonical text as a Python value (date, float) for the checks."""
    if not value:
        return None
    if kind == "date":
        return date.fromisoformat(value)
    if kind == "amount":
        return float(value)
    return value


def display(kind, value):
    """What the tab shows."""
    if not value:
        return ""
    if kind == "amount":
        return f"{float(value):,.2f}"
    if kind == "date":
        return f"{value[8:10]}/{value[5:7]}/{value[0:4]}"
    return value
