"""The built-in Dominican text rules (spec section D, R20-R27, Appendix A).

Pure functions on the normalised lines of R16: no Odoo, no database. Every
pattern is fixed and runs on one line at a time (R69).

A candidate value is a dict:

    {"key", "value", "source", "confidence", "detail_code", "detail_params"}

with the value in the canonical text form of tools/values.py.
"""

import re
from datetime import date

from stdnum.do import cedula as stdnum_cedula
from stdnum.do import rnc as stdnum_rnc

from .normalise import fold

# ----------------------------------------------------------------------
# Labels (Appendix A)
# ----------------------------------------------------------------------

RNC_LABELS = (
    "RNC",
    "R.N.C.",
    "RNC/Cédula",
    "RNC o Cédula",
    "Cédula",
    "RNC Cliente",
    "RNC del cliente",
    "RNC Comprador",
    "RNC del comprador",
    "RNC Adquiriente",
    "RNC Emisor",
)
BUYER_WORDS = ("cliente", "comprador", "adquiriente")
FISCAL_LABELS = (
    "NCF",
    "e-NCF",
    "eNCF",
    "No. Comprobante",
    "Comprobante Fiscal",
    "Número de Comprobante",
)
MODIFIED_LABELS = (
    "NCF modificado",
    "NCF Afectado",
    "Modifica al NCF",
    "Comprobante modificado",
    "e-NCF modificado",
)
ISSUE_DATE_LABELS = ("Fecha", "Fecha de emisión", "Fecha emisión", "Fecha factura")
EXPIRY_LABELS = (
    "Válido hasta",
    "Valida hasta",
    "Vencimiento de la secuencia",
    "Fecha de vencimiento de la secuencia",
    "Vence secuencia",
)
BARE_EXPIRY_LABELS = ("Vencimiento", "Fecha de vencimiento")
DUE_LABELS = ("Fecha límite de pago", "Pagar antes de", "Fecha de pago")
# R25: labels whose dates are not issue dates.
SECURITY_LABEL = "Código de Seguridad"
SIGNATURE_LABEL = "Fecha de Firma Digital"

# A.4, in matching order: (group, labels or a rate pattern, key)
AMOUNT_GROUPS = (
    (
        1,
        (
            "Total a pagar",
            "Total general",
            "Monto total",
            "Total factura",
            "Gran total",
        ),
        "total",
    ),
    (2, r"itbis\s*\(?\s*(\d{1,2})\s*%\s*\)?", "itbis_"),
    (
        3,
        r"(?:subtotal\s*gravado|monto\s*gravado|base\s*imponible|gravado)"
        r"\s*\(?\s*(\d{1,2})\s*%\s*\)?",
        "taxable_",
    ),
    (4, ("Total ITBIS", "ITBIS facturado", "ITBIS"), "itbis_any"),
    (
        5,
        (
            "Subtotal gravado",
            "Total gravado",
            "Monto gravado",
            "Gravado",
            "Base imponible",
        ),
        "taxable_any",
    ),
    (6, ("Subtotal exento", "Total exento", "Monto exento", "Exento"), "exempt"),
    (7, ("Propina legal", "Propina", "10% Ley"), "tip"),
    (8, ("ISC", "Impuesto selectivo", "Otros impuestos", "CDT"), "other_taxes"),
    (9, ("Total",), "total"),
    (10, ("Subtotal",), "taxable_any"),
)

# ----------------------------------------------------------------------
# Tokens
# ----------------------------------------------------------------------

# R20: 9 digits written 1-99-00902-9, 199-00902-9, 19900902-9 or 199009029; 11
# digits written 999-0000000-1 or plain.
RNC_RE = re.compile(
    r"(?<![\w-])(\d-\d{2}-\d{5}-\d|\d{3}-\d{5}-\d|\d{8}-\d|\d{3}-\d{7}-\d"
    r"|\d{11}|\d{9})(?![\w-])"
)
# R21: 606 Appendix B.3, and the same with fiscal type 16 for series B.
FISCAL_606_RE = re.compile(
    r"^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-5]|17)\d{8}"
    r"|E(?:3[1-4]|4[1345]|47)\d{10})$"
)
FISCAL_16_RE = re.compile(r"^B16\d{8}$")
FISCAL_DIGITS = {"A": 18, "P": 18, "Q": 18, "B": 10, "E": 12}
# R22
DATE_DMY_RE = re.compile(
    r"(?<![\d/.-])(\d{1,2})([/.-])(\d{1,2})\2(\d{4})(?![\d/.-]?\d)"
)
DATE_ISO_RE = re.compile(r"(?<![\d/.-])(\d{4})-(\d{2})-(\d{2})(?!\d)")
MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "set": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}
DATE_WORDS_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s+de\s+("
    + "|".join(sorted(MONTHS, key=len, reverse=True))
    + r")\.?\s+de\s+(\d{4})(?!\d)"
)
SIGNATURE_TIME_RE = re.compile(r"(?<!\d)(\d{2}-\d{2}-\d{4} \d{2}:\d{2}:\d{2})(?!\d)")
# R23: an amount, with an optional minus sign; a number followed by % is a
# rate. Currency marks before it are allowed and ignored.
AMOUNT_RE = re.compile(
    r"(?<![\w.,/-])(-?)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+,\d{2}"
    r"|\d+\.\d+|\d+,\d{2}|\d+)(?![\w/-]|[.,]\d)(\s*%)?"
)
CURRENCY_MARKS_RE = re.compile(r"RD\$|US\$|\$|DOP|USD|EUR|€")


def _label_pattern(label):
    words = fold(label).split()
    body = r"\s*".join(re.escape(word) for word in words)
    return re.compile(r"(?<!\w)" + body + r"(?!\w)\s*[.:]?")


class LabelSet:
    """Labels matched case- and accent-insensitively at a word boundary; at
    one position the longest label wins."""

    def __init__(self, labels):
        # labels: (label text, tag)
        self.labels = [(_label_pattern(text), tag, text) for text, tag in labels]

    def find(self, line):
        folded = fold(line)
        found = []
        for pattern, tag, text in self.labels:
            for match in pattern.finditer(folded):
                found.append((match.start(), match.end(), tag, text))
        found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
        result = []
        last_end = -1
        for item in found:
            if item[0] >= last_end:
                result.append(item)
                last_end = item[1]
        return result


RNC_SET = LabelSet([(label, "rnc") for label in RNC_LABELS])
FISCAL_SET = LabelSet(
    [(label, "fiscal") for label in FISCAL_LABELS]
    + [(label, "modified") for label in MODIFIED_LABELS]
)
DATE_SET = LabelSet(
    [(label, "issue") for label in ISSUE_DATE_LABELS]
    + [(label, "expiry") for label in EXPIRY_LABELS]
    + [(label, "bare") for label in BARE_EXPIRY_LABELS]
    + [(label, "due") for label in DUE_LABELS]
    + [(SIGNATURE_LABEL, "signature")]
)
SECURITY_SET = LabelSet([(SECURITY_LABEL, "security")])
SIGNATURE_SET = LabelSet([(SIGNATURE_LABEL, "signature")])


def lines_of(pages):
    """[(page, line number, text)], numbered from 1 per page (R16.3)."""
    return [
        (page_number, line_number, text)
        for page_number, lines in enumerate(pages, start=1)
        for line_number, text in enumerate(lines, start=1)
    ]


def candidate(key, value, confidence, line=None, source="text"):
    """A value found by a text rule, with its page, line and the line itself
    as source detail (R17)."""
    params = {}
    code = None
    if line is not None:
        params = {"page": line[0], "line": line[1], "text": line[2]}
        code = "text"
    return {
        "key": key,
        "value": value,
        "source": source,
        "confidence": confidence,
        "detail_code": code,
        "detail_params": params,
    }


# ----------------------------------------------------------------------
# R20: RNC
# ----------------------------------------------------------------------


def valid_rnc(number):
    """Community's check_vat_do: an RNC or a cédula with a right check digit."""
    return bool(stdnum_rnc.is_valid(number) or stdnum_cedula.is_valid(number))


def _digits(text):
    return "".join(ch for ch in text if ch.isdigit())


def labelled_rncs(lines):
    """R20: numbers after an RNC label on the same line within 25 characters,
    in reading order, each with its label."""
    found = []
    for line in lines:
        text = line[2]
        labels = RNC_SET.find(text)
        for index, (_start, end, _tag, label) in enumerate(labels):
            stop = labels[index + 1][0] if index + 1 < len(labels) else len(text)
            for match in RNC_RE.finditer(text, end, stop):
                if match.start() - end <= 25:
                    found.append(
                        {
                            "number": _digits(match.group(1)),
                            "label": fold(label),
                            "line": line,
                        }
                    )
                break
    return found


def read_rncs(lines, company_rnc, valid=valid_rnc):
    """R20.1-R20.4. Returns (candidates, labelled numbers)."""
    labelled = labelled_rncs(lines)
    values = []
    buyer = None
    others = []
    for item in labelled:
        if item["number"] == company_rnc:
            if buyer is None:
                buyer = item
        else:
            others.append(item)
    if buyer:
        values.append(candidate("buyer_rnc", buyer["number"], "high", buyer["line"]))

    def is_buyer_label(item):
        return any(word in item["label"] for word in BUYER_WORDS)

    issuers = [item for item in others if not is_buyer_label(item)] or others
    if issuers:
        issuer = issuers[0]
        distinct = {item["number"] for item in issuers}
        values.append(
            candidate(
                "supplier_rnc",
                issuer["number"],
                "high" if len(distinct) == 1 else "medium",
                issuer["line"],
            )
        )
        if buyer is None:
            for item in others:
                if item is not issuer and is_buyer_label(item):
                    values.append(
                        candidate("buyer_rnc", item["number"], "high", item["line"])
                    )
                    break
    if not labelled:
        for line in [line for line in lines if line[0] == 1]:
            for match in RNC_RE.finditer(line[2]):
                number = _digits(match.group(1))
                if number != company_rnc and valid(number):
                    values.append(candidate("supplier_rnc", number, "low", line))
                    return values, labelled
    return values, labelled


# ----------------------------------------------------------------------
# R21: fiscal numbers
# ----------------------------------------------------------------------


def fiscal_tokens(text):
    """R21: tokens that, after removing spaces and dashes inside them, are a
    fiscal number of the 606 pattern, or a B16. [(start, number)]."""
    found = []
    position = 0
    length = len(text)
    while position < length:
        char = text[position]
        letter = char.upper()
        if letter in FISCAL_DIGITS and (
            position == 0 or not text[position - 1].isalnum()
        ):
            needed = FISCAL_DIGITS[letter]
            digits = []
            index = position + 1
            previous_separator = False
            while index < length and len(digits) < needed:
                current = text[index]
                if current.isdigit():
                    digits.append(current)
                    previous_separator = False
                elif current in " -" and not previous_separator and digits:
                    previous_separator = True
                elif current == "-" and not digits:
                    previous_separator = True
                else:
                    break
                index += 1
            if len(digits) == needed and not (index < length and text[index].isalnum()):
                number = letter + "".join(digits)
                if FISCAL_606_RE.match(number) or FISCAL_16_RE.match(number):
                    found.append((position, number))
                    position = index
                    continue
        position += 1
    return found


def read_fiscal_numbers(lines):
    """R21.1-R21.3. Returns (candidates, numbers when several were found)."""
    tokens = []  # (order, line index, start, number)
    labels = []  # (line index, end, tag)
    for index, line in enumerate(lines):
        for start, number in fiscal_tokens(line[2]):
            tokens.append((index, start, number))
        for _start, end, tag, _label in FISCAL_SET.find(line[2]):
            labels.append((index, end, tag))

    def after(token, tag):
        index, start, _number = token
        return any(
            label_tag == tag
            and ((label_index == index and start >= end) or label_index == index - 1)
            for label_index, end, label_tag in labels
        )

    values = []
    modified = [token for token in tokens if after(token, "modified")]
    if modified:
        token = modified[0]
        values.append(
            candidate("modified_fiscal_number", token[2], "high", lines[token[0]])
        )
    others = [token for token in tokens if token not in modified]
    several = []
    labelled = [token for token in others if after(token, "fiscal")]
    if labelled:
        token = labelled[0]
        numbers = sorted({other[2] for other in others})
        confidence = "high"
        if len(numbers) > 1:
            confidence = "medium"
            several = numbers
        values.append(candidate("fiscal_number", token[2], confidence, lines[token[0]]))
    elif others:
        token = others[0]
        values.append(candidate("fiscal_number", token[2], "low", lines[token[0]]))
    return values, several


# ----------------------------------------------------------------------
# R22: dates
# ----------------------------------------------------------------------


def _make_date(year, month, day_number):
    try:
        return date(int(year), int(month), int(day_number))
    except ValueError:
        return None


def dates_in(text):
    """R22: [(start, end, date)] of the possible dates of a line."""
    found = []
    for match in DATE_DMY_RE.finditer(text):
        value = _make_date(match.group(4), match.group(3), match.group(1))
        if value:
            found.append((match.start(), match.end(), value))
    for match in DATE_ISO_RE.finditer(text):
        value = _make_date(match.group(1), match.group(2), match.group(3))
        if value:
            found.append((match.start(), match.end(), value))
    for match in DATE_WORDS_RE.finditer(fold(text)):
        value = _make_date(match.group(3), MONTHS[match.group(2)], match.group(1))
        if value:
            found.append((match.start(), match.end(), value))
    found.sort()
    return found


def parse_date_text(text):
    """A date as a person types it (R22 formats): the first one, or None."""
    found = dates_in(text or "")
    return found[0][2] if found else None


def _expiry_and_due(labelled):
    """R22.2: a bare label on 31 December is the expiry, otherwise a due date."""
    expiry = due = None
    for tag, entry in labelled:
        if tag == "expiry" or (
            tag == "bare" and (entry[2].month, entry[2].day) == (12, 31)
        ):
            expiry = expiry or entry
        elif tag in ("due", "bare"):
            due = due or entry
    return expiry, due


def read_dates(lines):
    """R22.1-R22.3"""
    all_dates = []  # (line index, start, date)
    for index, line in enumerate(lines):
        for start, _end, value in dates_in(line[2]):
            all_dates.append((index, start, value))

    def first_after(index, end):
        same = [d for d in all_dates if d[0] == index and d[1] >= end]
        if same:
            return same[0]
        following = [d for d in all_dates if d[0] == index + 1]
        return following[0] if following else None

    labelled = []  # (tag, date entry)
    for index, line in enumerate(lines):
        for _start, end, tag, _label in DATE_SET.find(line[2]):
            entry = first_after(index, end)
            if entry:
                labelled.append((tag, entry))
    used = set()
    values = []
    expiry, due = _expiry_and_due(labelled)
    for key, entry in (("ncf_expiry", expiry), ("due_date", due)):
        if entry:
            used.add(entry)
            values.append(candidate(key, entry[2].isoformat(), "high", lines[entry[0]]))
    issue = next(
        (entry for tag, entry in labelled if tag == "issue" and entry not in used),
        None,
    )
    if issue:
        values.append(
            candidate("invoice_date", issue[2].isoformat(), "high", lines[issue[0]])
        )
    else:
        first = next(
            (
                entry
                for entry in all_dates
                if lines[entry[0]][0] == 1
                and entry not in used
                and not SIGNATURE_SET.find(lines[entry[0]][2])
            ),
            None,
        )
        if first:
            values.append(
                candidate("invoice_date", first[2].isoformat(), "low", lines[first[0]])
            )
    return values


# ----------------------------------------------------------------------
# R23: amounts
# ----------------------------------------------------------------------


def parse_number(text):
    """R23: 1,234.56, 1234.56, 1.234,56 (when the last separator is a comma
    followed by exactly two digits) or 1234."""
    text = text.strip()
    negative = text.startswith("-")
    text = text.lstrip("-")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _sep, tail = text.rpartition(",")
        if len(tail) == 2 and "," not in head:
            text = f"{head}.{tail}"
        else:
            text = text.replace(",", "")
    try:
        value = round(float(text), 2)
    except ValueError:
        return None
    return -value if negative else value


def amounts_in(text, start=0):
    """R23: [(start, value)] of the amounts of a line from `start`; rates
    (numbers followed by %) are not amounts."""
    found = []
    for match in AMOUNT_RE.finditer(text, start):
        if match.group(3):
            continue
        value = parse_number(match.group(1) + match.group(2))
        if value is not None:
            found.append((match.start(), value))
    return found


def parse_amount_text(text):
    """An amount as a person types it: currency marks and spaces ignored."""
    cleaned = CURRENCY_MARKS_RE.sub("", text or "").replace(" ", "")
    if not cleaned:
        return None
    match = AMOUNT_RE.fullmatch(cleaned)
    if not match or match.group(3):
        return None
    return parse_number(match.group(1) + match.group(2))


def _group_sets():
    compiled = []
    for group, labels, key in AMOUNT_GROUPS:
        if isinstance(labels, str):
            compiled.append((group, re.compile(r"(?<!\w)" + labels + r"\s*[.:]?"), key))
        else:
            compiled.append((group, LabelSet([(label, key) for label in labels]), key))
    return compiled


GROUP_SETS = _group_sets()


def _occurrences(matcher, text):
    """[(start, end, rate or None)] of a group's labels on a line."""
    if isinstance(matcher, LabelSet):
        return [(start, end, None) for start, end, _tag, _label in matcher.find(text)]
    return [
        (match.start(), match.end(), match.group(1))
        for match in matcher.finditer(fold(text))
    ]


def read_amounts(lines, rates):
    """R23.1-R23.3 for every group of Appendix A.4, in the table's order.
    `rates` are the ITBIS rates of R43.1 (integers)."""
    rate_names = {str(rate) for rate in rates}
    used_lines = set()
    found = {}
    for group, matcher, key in GROUP_SETS:
        if group == 9 and "total" in found:
            continue
        if group == 10 and ("taxable_any" in found or "exempt" in found):
            continue
        occurrences = []
        for index, line in enumerate(lines):
            for start, end, rate in _occurrences(matcher, line[2]):
                occurrences.append((index, start, end, rate))
        # R23.1: from the end of the document backwards.
        occurrences.sort(reverse=True)
        results = {}
        for index, _start, end, rate in occurrences:
            if index in used_lines:
                continue
            if rate is not None:
                if str(int(rate)) not in rate_names:
                    continue
                value_key = f"{key}{int(rate)}"
            else:
                value_key = key
            on_line = amounts_in(lines[index][2], end)
            source_index = index
            if on_line:
                amount = on_line[-1][1]
            else:
                following = (
                    amounts_in(lines[index + 1][2]) if index + 1 < len(lines) else []
                )
                if not following:
                    continue
                amount = following[0][1]
                source_index = index + 1
            results.setdefault(value_key, []).append((index, source_index, amount))
        for value_key, hits in results.items():
            index, source_index, amount = hits[0]
            used_lines.add(index)
            if source_index != index:
                used_lines.add(source_index)
            confidence = "high"
            if len({hit[2] for hit in hits}) > 1:
                confidence = "medium"
            if group == 10:
                confidence = "low"
            found[value_key] = candidate(
                value_key, f"{amount:.2f}", confidence, lines[source_index]
            )
    return list(found.values())


# ----------------------------------------------------------------------
# R24, R25
# ----------------------------------------------------------------------


def read_currency(lines):
    """R24: USD or EUR when the text names them; DOP otherwise (the company
    default, given by the caller)."""
    for line in lines:
        folded = fold(line[2])
        if (
            "us$" in folded
            or re.search(r"(?<!\w)usd(?!\w)", folded)
            or re.search(r"(?<!\w)dolares(?!\w)", folded)
        ):
            return candidate("currency", "USD", "low", line)
    for line in lines:
        folded = fold(line[2])
        if "€" in folded or re.search(r"(?<!\w)eur(?!\w)", folded):
            return candidate("currency", "EUR", "low", line)
    return None


def _is_label_line(text):
    if (
        RNC_SET.find(text)
        or FISCAL_SET.find(text)
        or DATE_SET.find(text)
        or SECURITY_SET.find(text)
    ):
        return True
    return any(_occurrences(matcher, text) for _group, matcher, _key in GROUP_SETS)


def read_other(lines):
    """R25: supplier name, security code and signature time."""
    values = []
    for line in lines:
        if line[0] != 1:
            break
        if not _is_label_line(line[2]) and sum(ch.isalpha() for ch in line[2]) >= 3:
            values.append(candidate("supplier_name", line[2], "low", line))
            break
    for index, line in enumerate(lines):
        labels = SECURITY_SET.find(line[2])
        if not labels:
            continue
        rest = line[2][labels[0][1] :].split()
        if not rest and index + 1 < len(lines):
            rest = lines[index + 1][2].split()
            line = lines[index + 1]
        if rest and len(rest[0]) == 6:
            values.append(candidate("security_code", rest[0], "high", line))
            break
    for index, line in enumerate(lines):
        labels = SIGNATURE_SET.find(line[2])
        if not labels:
            continue
        match = SIGNATURE_TIME_RE.search(line[2], labels[0][1])
        if not match and index + 1 < len(lines):
            line = lines[index + 1]
            match = SIGNATURE_TIME_RE.search(line[2])
        if match:
            values.append(candidate("signature_time", match.group(1), "high", line))
            break
    return values


# ----------------------------------------------------------------------
# R26: document kind
# ----------------------------------------------------------------------


def fiscal_type(number):
    """The two digits after the series letter (Terms); legacy A/P/Q numbers
    carry them after eight digits."""
    number = number or ""
    if not number:
        return ""
    if number[0] in "BE":
        return number[1:3]
    if number[0] in "APQ" and len(number) == 19:
        return number[9:11]
    return ""


def document_kind(number):
    """R26"""
    kind = fiscal_type(number)
    if kind in ("03", "33"):
        return "debit"
    if kind in ("04", "34"):
        return "credit"
    if kind in ("02", "32"):
        return "consumer"
    if kind in ("11", "13", "17", "41", "43", "47"):
        return "buyer_issued"
    return "invoice"


# ----------------------------------------------------------------------
# Everything of section D
# ----------------------------------------------------------------------


def read_text(pages, company_rnc, rates, valid=valid_rnc):
    """R20-R25 on the normalised pages.

    :returns: dict with "values" (candidates), "labelled_rncs" (the numbers
        after an RNC label, for R11 own_document), "several_fiscal_numbers",
        and the provisional "taxable_any" / "itbis_any" amounts (R23).
    """
    lines = lines_of(pages)
    values = []
    rnc_values, labelled = read_rncs(lines, company_rnc, valid)
    values += rnc_values
    fiscal_values, several = read_fiscal_numbers(lines)
    values += fiscal_values
    values += read_dates(lines)
    values += read_amounts(lines, rates)
    currency = read_currency(lines)
    if currency:
        values.append(currency)
    values += read_other(lines)
    return {
        "values": values,
        "labelled_rncs": [item["number"] for item in labelled],
        "several_fiscal_numbers": several,
    }


# ----------------------------------------------------------------------
# R27: computed amounts
# ----------------------------------------------------------------------


def _computed(key, value, inputs, **formula):
    confidence = (
        "medium" if all(i.get("confidence") == "high" for i in inputs) else "low"
    )
    return {
        "key": key,
        "value": f"{value:.2f}",
        "source": "computed",
        "confidence": confidence,
        "detail_code": "computed",
        "detail_params": formula,
    }


def _amount(current, key):
    item = current.get(key)
    return float(item["value"]) if item and item.get("value") else None


def _rate_keys(current, prefix):
    return [
        key
        for key in current
        if key.startswith(prefix) and key[len(prefix) :].isdigit()
    ]


def _step_1(current):
    """R27 step 1: one rate on one side names the rate of the other side."""
    taxable_rates = _rate_keys(current, "taxable_")
    itbis_rates = _rate_keys(current, "itbis_")
    if "taxable_any" in current and len(itbis_rates) == 1 and not taxable_rates:
        rate = itbis_rates[0].split("_")[1]
        current[f"taxable_{rate}"] = dict(
            current.pop("taxable_any"), key=f"taxable_{rate}"
        )
    taxable_rates = _rate_keys(current, "taxable_")
    if "itbis_any" in current and len(taxable_rates) == 1 and not itbis_rates:
        rate = taxable_rates[0].split("_")[1]
        current[f"itbis_{rate}"] = dict(current.pop("itbis_any"), key=f"itbis_{rate}")


def _step_3(current):
    """R27 step 3: the taxable amount as what is left of the total."""
    total = _amount(current, "total")
    if (
        "itbis_any" not in current
        or "taxable_any" in current
        or _rate_keys(current, "taxable_")
        or total is None
    ):
        return
    value = (
        total
        - (_amount(current, "exempt") or 0.0)
        - _amount(current, "itbis_any")
        - (_amount(current, "tip") or 0.0)
        - (_amount(current, "other_taxes") or 0.0)
    )
    inputs = [
        current[k]
        for k in ("total", "exempt", "itbis_any", "tip", "other_taxes")
        if k in current
    ]
    current["taxable_any"] = _computed(
        "taxable_any", round(value, 2), inputs, formula="difference", total=total
    )


def _step_2(current, rates, notes):
    """R27 step 2: split an amount without a rate by the rate that fits."""
    if "taxable_any" not in current and "itbis_any" not in current:
        return
    base = _amount(current, "taxable_any")
    itbis = _amount(current, "itbis_any")
    matching = []
    if base is not None and itbis is not None:
        matching = [
            rate for rate in rates if abs(itbis - round(base * rate / 100, 2)) <= 1.00
        ]
    if len(matching) != 1:
        notes["itbis_rate_unknown"] = {"itbis": itbis or 0.0, "base": base or 0.0}
        current.pop("taxable_any", None)
        current.pop("itbis_any", None)
        return
    rate = matching[0]
    inputs = [current["taxable_any"], current["itbis_any"]]
    params = {"formula": "split", "itbis": itbis, "rate": rate, "base": base}
    taxable = current.pop("taxable_any")
    current.pop("itbis_any")
    if taxable.get("source") == "computed":
        current[f"taxable_{rate}"] = dict(taxable, key=f"taxable_{rate}")
    else:
        current[f"taxable_{rate}"] = _computed(
            f"taxable_{rate}", base, inputs, **params
        )
    current[f"itbis_{rate}"] = _computed(f"itbis_{rate}", itbis, inputs, **params)


def _step_4(current, notes):
    """R27 step 4: the exempt or the taxable amount from the total."""
    total = _amount(current, "total")
    if total is None or "itbis_rate_unknown" in notes:
        return
    taxable_keys = _rate_keys(current, "taxable_")
    itbis_keys = _rate_keys(current, "itbis_")
    others = sum(
        _amount(current, k) or 0.0 for k in (*itbis_keys, "tip", "other_taxes")
    )
    inputs = [
        current[k]
        for k in (*taxable_keys, *itbis_keys, "tip", "other_taxes", "total")
        if k in current
    ]
    if taxable_keys and "exempt" not in current:
        value = round(
            total - others - sum(_amount(current, k) for k in taxable_keys), 2
        )
        if value > 0.05:
            current["exempt"] = _computed(
                "exempt", value, inputs, formula="difference", total=total
            )
    elif not taxable_keys and "exempt" in current and itbis_keys:
        value = round(total - others - _amount(current, "exempt"), 2)
        if value > 0.05 and len(itbis_keys) == 1:
            rate = itbis_keys[0].split("_")[1]
            current[f"taxable_{rate}"] = _computed(
                f"taxable_{rate}",
                value,
                inputs + [current["exempt"]],
                formula="difference",
                total=total,
            )


def _step_5(current):
    """R27 step 5: the total as the sum of its parts."""
    if _amount(current, "total") is not None:
        return
    keys = [
        k
        for k in (
            *_rate_keys(current, "taxable_"),
            *_rate_keys(current, "itbis_"),
            "exempt",
            "tip",
            "other_taxes",
        )
        if k in current
    ]
    if keys:
        value = round(sum(_amount(current, k) for k in keys), 2)
        current["total"] = _computed(
            "total", value, [current[k] for k in keys], formula="sum"
        )


def compute_amounts(current, rates):
    """R27 on the current values {key: candidate}. Returns (new current
    values, notes): taxable_any and itbis_any are split by rate or left in
    the notes for check itbis_rate_unknown. Computed values never replace a
    value read from the document; they fill gaps."""
    current = dict(current)
    notes = {}
    _step_1(current)
    _step_3(current)
    _step_2(current, rates, notes)
    _step_4(current, notes)
    _step_5(current)
    return current, notes
