"""Section B of specs/l10n_do_rnc_registry.md: normalisation, kind and check
digits of Dominican RNC and cédula numbers. Pure functions, no ORM."""

import re

from stdnum.do import cedula as stdnum_cedula
from stdnum.do import rnc as stdnum_rnc

NON_DIGITS = re.compile(r"[^0-9]")

KIND_RNC = "rnc"
KIND_CEDULA = "cedula"
KIND_NONE = "none"
KIND_WRONG_LENGTH = "wrong_length"
KINDS = [
    (KIND_RNC, "RNC"),
    (KIND_CEDULA, "Cédula"),
    (KIND_NONE, "None"),
    (KIND_WRONG_LENGTH, "Wrong length"),
]

RNC_WEIGHTS = (7, 9, 8, 6, 5, 4, 3, 2)


def normalize(text):
    """R6: keep only the digits 0-9, leading zeros included."""
    return NON_DIGITS.sub("", text or "")


def number_kind(number):
    """R8: kind of a normalised number."""
    if not number:
        return KIND_NONE
    if len(number) == 9:
        return KIND_RNC
    if len(number) == 11:
        return KIND_CEDULA
    return KIND_WRONG_LENGTH


def rnc_check_digit(number):
    """R9: expected ninth digit of an RNC (modulus 11)."""
    total = sum(int(d) * w for d, w in zip(number[:8], RNC_WEIGHTS, strict=True))
    remainder = total % 11
    if remainder == 0:
        return 2
    if remainder == 1:
        return 1
    return 11 - remainder


def cedula_check_digit(number):
    """R10: expected eleventh digit of a cédula (Luhn)."""
    total = 0
    for position, digit in enumerate(number[:10], start=1):
        product = int(digit) * (2 if position % 2 == 0 else 1)
        if product >= 10:
            product = product // 10 + product % 10
        total += product
    return (10 - total % 10) % 10


def check_digit_passes(number):
    """R9-R11 without the registry: True or False for an RNC or a cédula,
    None for other kinds. Numbers on stdnum's exception lists pass (R11)."""
    kind = number_kind(number)
    if kind == KIND_RNC:
        return (
            int(number[8]) == rnc_check_digit(number) or number in stdnum_rnc.whitelist
        )
    if kind == KIND_CEDULA:
        return (
            int(number[10]) == cedula_check_digit(number)
            or number in stdnum_cedula.whitelist
        )
    return None
