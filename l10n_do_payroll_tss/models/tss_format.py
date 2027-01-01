# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""How a TSS file is written (R50-R52 and Appendix A of
specs/l10n_do_payroll_filings.md), and the code lists of Appendix C."""

import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
# R47 T-E13: 13 digits, a point and 2 decimals.
MAX_AMOUNT = Decimal("9999999999999.99")
# Appendix C.4: the characters TSS's templates accept in names.
NAME_CHARS = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz -'`ÁÄÉËÍÏÑÓÖÚÜáäéëíïñóöúÿ"
)
NAME_LENGTHS = {"first_names": 50, "last_name1": 40, "last_name2": 40}
LINE_ENDS = {"crlf": "\r\n", "lf": "\n"}
# Appendix C.1: income types, with the list (DT1) each comes from.
INCOME_TYPES = [
    ("0001", "Normal", "both"),
    ("0002", "Trabajador ocasional (no fijo)", "instructivo"),
    ("0003", "Asalariado por hora o labora tiempo parcial", "instructivo"),
    ("0004", "No laboró mes completo por razones varias", "instructivo"),
    ("0005", "Salario prorrateado semanal/bisemanal", "instructivo"),
    ("0006", "Pensionado antes de la Ley 87-01", "both"),
    ("0007", "Exento por Ley de pago al SDSS", "instructivo"),
    ("0008", "Trabajador con salario sectorizado", "instructivo"),
    ("0009", "Entrada de trabajador", "plantilla"),
    ("0010", "Salida de trabajador", "plantilla"),
    ("0011", "Trabajador con jornada reducida", "plantilla"),
]
DEFAULT_INCOME_TYPE = "0001"
# DT1: the codes of each list; the codes both lists give the same meaning.
INCOME_LISTS = {
    "instructivo": tuple(c for c, _n, lst in INCOME_TYPES if lst != "plantilla"),
    "plantilla": tuple(c for c, _n, lst in INCOME_TYPES if lst != "instructivo"),
}
SHARED_INCOME_TYPES = ("0001", "0006")
# Appendix C.3: exempt income codes the files admit (T-E15).
EXEMPT_CODES = ("01", "02", "03")
# R47 T-E6: weights of TSS's NSS check digit.
NSS_WEIGHTS = (4, 5, 2, 3, 7, 9, 2, 6)
PENSIONER = "0006"
# Appendix C.2: the change types of an NV.
CHANGE_TYPES = [
    ("IN", "IN: hire"),
    ("SA", "SA: exit"),
    ("VC", "VC: vacation"),
    ("LV", "LV: voluntary leave"),
    ("LM", "LM: maternity leave"),
    ("LD", "LD: disability leave"),
    ("AD", "AD: data or salary update"),
]
# R38: the change types of a time off, which have an end date.
LEAVES = ("VC", "LV", "LM", "LD")
# R37: the change types whose line writes the balance in favour.
BALANCE_CHANGES = ("IN", "AD", "SA")
# R35 (our design): on the same day, hires first and exits last.
CHANGE_ORDER = ("IN", "AD", "VC", "LV", "LM", "LD", "SA")
# R39: what a payroll officer may change on a line of a draft NV.
NV_AMOUNTS = (
    "salary_ss",
    "salary_isr",
    "other_pay",
    "other_employers_pay",
    "salary_infotep",
    "balance_applied",
    "balance_available",
)
NV_EDITABLE = ("change_type", "date_start", "date_end", *NV_AMOUNTS, "excluded")


def money(value):
    """A Decimal rounded half up to the cent."""
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def digits(value):
    """The digits of a value, in order."""
    return re.sub(r"\D", "", value or "")


def amount(value):
    """R51: 16 positions, 13 digits with leading zeros, a point, 2 decimals."""
    return f"{money(value):016.2f}"


def left(value, length):
    """R51: text and document numbers, left-aligned, spaces on the right."""
    return (value or "").ljust(length)


def right(value, length):
    """R51: RNCs, sex and dates, right-aligned, spaces on the left."""
    return (value or "").rjust(length)


def day(value):
    """R51: a date as DDMMAAAA, or spaces."""
    return value.strftime("%d%m%Y") if value else " " * 8


def human_date(value):
    """A date as people read it in the Dominican Republic: DD/MM/AAAA."""
    return value.strftime("%d/%m/%Y")


def period(value):
    """R51: a period as MMAAAA."""
    return value.strftime("%m%Y")


def nss_is_valid(number):
    """R47 T-E6: 9 digits whose digits 1-8 times the weights, summed, modulo 9
    give digit 9."""
    if not number or len(number) != 9 or not number.isdigit():
        return False
    total = sum(int(d) * w for d, w in zip(number[:8], NSS_WEIGHTS, strict=True))
    return total % 9 == int(number[8])


def without_accents(value):
    """R18 ``ascii``: accented letters without their accent (ñ → n)."""
    decomposed = unicodedata.normalize("NFKD", value or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def encodable(value, encoding):
    """The text as it is written with ``encoding`` (R18), or None when a
    character cannot be written (T-E17)."""
    if encoding == "ascii":
        value = without_accents(value)
    try:
        return value.encode(encoding)
    except UnicodeEncodeError:
        return None


def bad_characters(value, allowed):
    """The characters of ``value`` outside ``allowed``, once each, in order."""
    seen = []
    for char in value or "":
        if char not in allowed and char not in seen:
            seen.append(char)
    return seen


def write_records(records, encoding, line_end):
    """R50, R52: each record followed by the line end, the last included, in
    the chosen encoding; nothing else."""
    text = "".join(record + LINE_ENDS[line_end] for record in records)
    if encoding == "ascii":
        text = without_accents(text)
    return text.encode(encoding)
