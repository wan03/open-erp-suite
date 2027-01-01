# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The monthly computation of section F of specs/l10n_do_payroll.md, in decimal
arithmetic and with no database access, so that every amount can be checked
against the worked examples to the cent.

Amounts are rounded half up to the cent on their own line (section F). Figures
come in through ``fig(code)`` and decisions through ``decision(code)``; both are
given by the caller, which records what is missing (R11, R21)."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")
TWELVE = Decimal("12")


def dec(value):
    """A Decimal from a float, int, str or Decimal, without binary noise."""
    if isinstance(value, Decimal):
        return value
    if value is None or value is False:
        return ZERO
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(str(value))


def money(value):
    """Rounded half up to the cent."""
    return dec(value).quantize(CENT, rounding=ROUND_HALF_UP)


def isr_tax(scale, annual):
    """Annual tax of Appendix B for the annual income ``annual``, unrounded.

    ``scale`` is the list of brackets: tax = fijo + tasa x (income - sobre) in the
    first bracket whose top (``hasta``) is at or above the income, the last one
    having no top. A negative or zero income pays nothing (R51)."""
    annual = dec(annual)
    if annual <= ZERO:
        return ZERO
    for bracket in scale:
        top = bracket.get("hasta")
        if top is None or annual <= dec(top):
            tax = dec(bracket["fijo"]) + dec(bracket["tasa"]) * (
                annual - dec(bracket["sobre"])
            )
            return max(tax, ZERO)
    return ZERO


def check_scale(scale):
    """The reasons why a scale is not valid (Appendix B): brackets ascending,
    each one starting where the previous one ends, only the last one open.
    Brackets are dicts with ``desde`` (optional), ``hasta``, ``fijo``, ``tasa``
    and ``sobre``. An empty list means the scale is valid."""
    problems = []
    if not scale:
        return ["empty"]
    previous_top = ZERO
    for index, bracket in enumerate(scale):
        last = index == len(scale) - 1
        top = bracket.get("hasta")
        start = bracket.get("desde")
        if start is not None and dec(start) != previous_top:
            problems.append("gap" if dec(start) > previous_top else "overlap")
        if top is None:
            if not last:
                problems.append("open")
            break
        if dec(top) <= previous_top:
            problems.append("descending")
        if last:
            problems.append("closed")
        previous_top = dec(top)
    return problems
