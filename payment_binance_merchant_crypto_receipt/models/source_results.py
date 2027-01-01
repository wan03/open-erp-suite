# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Helpers for the rows of ``account.crypto.place._crypto_source_rows``
(spec R82): the format of ``account_crypto_reconcile``, a list of rows or a
dict with ``rows``, ``balance`` and ``money_balances``."""

import calendar
from datetime import datetime, timezone
from decimal import Decimal

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    decimal_text,
    to_decimal,
)


def as_text(value, default="0"):
    """A number from a JSON answer as decimal text, as it was written when it
    came as text (``"0.00200000"`` stays so)."""
    if value is None or value is False or value == "":
        return default
    if isinstance(value, float):
        return format(Decimal(repr(value)), "f")
    return str(value).strip()


def unix_seconds(value):
    """Unix seconds of a naive UTC datetime."""
    return calendar.timegm(value.timetuple())


def from_unix_seconds(value):
    """A naive UTC datetime from Unix seconds, or None."""
    try:
        return datetime.fromtimestamp(int(value), timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def merge_source_results(first, second):
    """Both results of the hook as one: the rows of both, the balances
    added. ``None`` (no source) leaves the other as it is."""
    if first is None:
        return second
    if second is None:
        return first

    def as_dict(result):
        if isinstance(result, dict):
            return result
        return {"rows": list(result or [])}

    first, second = as_dict(first), as_dict(second)
    balances = [
        result.get("balance")
        for result in (first, second)
        if result.get("balance") not in (None, False, "")
    ]
    money = dict(first.get("money_balances") or {})
    for code, amount in (second.get("money_balances") or {}).items():
        money[code] = (
            decimal_text(to_decimal(money[code]) + to_decimal(amount))
            if code in money
            else amount
        )
    return {
        "rows": list(first.get("rows") or []) + list(second.get("rows") or []),
        "balance": decimal_text(sum((to_decimal(b) for b in balances), Decimal(0)))
        if len(balances) > 1
        else (balances[0] if balances else None),
        "money_balances": money,
    }
