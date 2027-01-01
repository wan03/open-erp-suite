"""Supplier layout rules (spec R28, R29) as pure functions.

A rule is a dict with "key", "expression", "date_format" and
"decimal_separator". Rules run on the whole normalised text with re.MULTILINE.
"""

import re
from datetime import datetime

from . import textrules, values

MAX_EXPRESSION = 500
DATE_PATTERNS = {
    "dd/mm/yyyy": "%d/%m/%Y",
    "dd-mm-yyyy": "%d-%m-%Y",
    "dd.mm.yyyy": "%d.%m.%Y",
    "yyyy-mm-dd": "%Y-%m-%d",
}


def expression_error(expression):
    """R28: None when the expression compiles, has exactly one group and at
    most 500 characters; else a short reason (not shown to users)."""
    if not expression or len(expression) > MAX_EXPRESSION:
        return "length"
    try:
        compiled = re.compile(expression, re.MULTILINE)
    except (re.error, RecursionError, OverflowError):
        return "syntax"
    if compiled.groups != 1:
        return "groups"
    return None


class Document:
    """The normalised pages as one text, with the page and line of each
    position (R17 source detail)."""

    def __init__(self, pages):
        self.lines = textrules.lines_of(pages)
        self.text = "\n".join(line[2] for line in self.lines)
        self.starts = []
        position = 0
        for line in self.lines:
            self.starts.append(position)
            position += len(line[2]) + 1

    def line_at(self, position):
        index = 0
        for number, start in enumerate(self.starts):
            if start > position:
                break
            index = number
        return self.lines[index] if self.lines else None


def parse_amount(text, separator):
    """R28: an amount written with the rule's decimal separator."""
    cleaned = textrules.CURRENCY_MARKS_RE.sub("", text).replace(" ", "").strip()
    if separator == ",":
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", cleaned):
        raise ValueError(text)
    return f"{float(cleaned):.2f}"


def parse_date(text, date_format):
    """R28: a date in the rule's format of R22."""
    pattern = DATE_PATTERNS.get(date_format)
    if pattern:
        try:
            return datetime.strptime(text.strip(), pattern).date().isoformat()
        except ValueError as error:
            raise ValueError(text) from error
    found = textrules.parse_date_text(text)
    if not found:
        raise ValueError(text)
    return found.isoformat()


def parse_value(kind, text, rule):
    """The captured text as the canonical value of its key."""
    if kind == "amount":
        return parse_amount(text, rule.get("decimal_separator") or ".")
    if kind == "date":
        return parse_date(text, rule.get("date_format"))
    parsed = values.parse(kind, text)
    if not parsed:
        raise ValueError(text)
    return parsed


def apply_rules(rules, pages, kinds):
    """R29: run each rule on the whole text.

    :param kinds: {key: value type} of R18
    :returns: (found, errors): found is {key: (value, confidence, line)},
        errors is [(key, captured text or None, error text or None)]
    """
    document = Document(pages)
    found = {}
    errors = []
    for rule in rules:
        key = rule["key"]
        if key in found:
            continue
        try:
            matches = list(re.finditer(rule["expression"], document.text, re.MULTILINE))
        except (re.error, RecursionError, OverflowError) as error:
            errors.append((key, None, str(error)))
            continue
        if not matches:
            continue
        captured = matches[0].group(1)
        if captured is None:
            continue
        try:
            value = parse_value(kinds.get(key, "text"), captured, rule)
        except ValueError:
            errors.append((key, captured, None))
            continue
        confidence = "high" if len(matches) == 1 else "medium"
        found[key] = (value, confidence, document.line_at(matches[0].start(1)))
    return found, errors
