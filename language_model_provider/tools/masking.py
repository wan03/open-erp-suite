# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Masking of names, e-mail addresses, phone numbers and identity numbers
(spec crm_lead_suggestion R40).

Usage::

    masker = Masker()
    masker.add_person("Carla Ficticia")      # -> [NOMBRE_1]
    masked = masker.mask(text)
    original = masker.unmask(model_text)

Known limits (CONFIGURE.md): local 7-digit numbers, names the masker was not
told about, and addresses are not masked by patterns.
"""

import re

LABELS = {
    "person": "NOMBRE",
    "company": "EMPRESA",
    "email": "CORREO",
    "phone": "TELEFONO",
    "identifier": "ID",
}
KIND_BY_LABEL = {label: kind for kind, label in LABELS.items()}

# R40 rule 3, in the order they run.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CEDULA_RE = re.compile(r"(?<!\d)\d{3}-\d{7}-\d(?!\d)")
RNC_RE = re.compile(r"(?<!\d)\d-\d{2}-\d{5}-\d(?!\d)")
PHONE_RE = re.compile(r"(?<![\w+])\+?\(?\d(?:[ .()\-]{0,2}\d){9,14}(?!\d)")
NINE_DIGITS_RE = re.compile(r"(?<!\d)\d{9}(?!\d)")
DATE_IN_PHONE_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}")
PATTERNS = (
    ("email", EMAIL_RE),
    ("identifier", CEDULA_RE),
    ("identifier", RNC_RE),
    ("phone", PHONE_RE),
    ("identifier", NINE_DIGITS_RE),
)
NAME_PART_RE = re.compile(r"[^\W\d_]{3,}")
PLACEHOLDER_RE = re.compile(r"\[(NOMBRE|EMPRESA|CORREO|TELEFONO|ID)_(\d+)\]")

# While masking, replaced values are held as tokens of private-use characters,
# which no word boundary, digit or e-mail pattern can match again.
TOKEN_START = "\ue000"
TOKEN_END = "\ue001"
TOKEN_DIGIT_BASE = 0xE010
TOKEN_RE = re.compile("\ue000([\ue010-\ue019]+)\ue001")
PRIVATE_RE = re.compile("[\ue000\ue001\ue010-\ue019]")


def _digits(value):
    return "".join(ch for ch in value if ch.isdigit())


class Masker:
    """Replaces personal values by placeholders and puts them back (R40)."""

    def __init__(self):
        self._entries = []  # [(kind, value, placeholder)]
        self._index_by_key = {}  # (kind, key) -> entry index
        self._counters = dict.fromkeys(LABELS, 0)
        self._literals = []  # [(order, value, case_insensitive, entry index)]
        self._literal_values = set()

    # -- adding known values ---------------------------------------------------

    @staticmethod
    def _key(kind, value):
        if kind == "phone":
            # R40 rule 4: the same phone when the last 10 digits are equal.
            return _digits(value)[-10:]
        if kind == "identifier":
            # R40 rule 5: the same identifier when the digits are equal.
            return _digits(value) or value.casefold()
        return value.casefold()

    def _entry(self, kind, value):
        """The entry index of ``value``, created with the next number if new."""
        key = (kind, self._key(kind, value))
        index = self._index_by_key.get(key)
        if index is None:
            self._counters[kind] += 1
            placeholder = f"[{LABELS[kind]}_{self._counters[kind]}]"
            self._entries.append((kind, value, placeholder))
            index = len(self._entries) - 1
            self._index_by_key[key] = index
        return index

    def _add_literal(self, value, case_insensitive, index):
        marker = (value.casefold() if case_insensitive else value, case_insensitive)
        if marker in self._literal_values:
            return
        self._literal_values.add(marker)
        self._literals.append((len(self._literals), value, case_insensitive, index))

    @staticmethod
    def _clean(value):
        if not value or not isinstance(value, str):
            return ""
        return PRIVATE_RE.sub("", value).strip()

    def add_person(self, name):
        name = self._clean(name)
        if len(name) < 3:
            return None
        index = self._entry("person", name)
        self._add_literal(name, True, index)
        # R40 rule 2: each word of three letters or more, case-sensitive.
        for part in NAME_PART_RE.findall(name):
            self._add_literal(part, False, index)
        return self._entries[index][2]

    def add_company(self, name):
        name = self._clean(name)
        if len(name) < 3:
            return None
        index = self._entry("company", name)
        self._add_literal(name, True, index)
        return self._entries[index][2]

    def add_email(self, email):
        email = self._clean(email)
        if not email:
            return None
        index = self._entry("email", email)
        self._add_literal(email, True, index)
        return self._entries[index][2]

    def add_phone(self, phone):
        phone = self._clean(phone)
        if not _digits(phone):
            return None
        index = self._entry("phone", phone)
        self._add_literal(phone, False, index)
        return self._entries[index][2]

    def add_identifier(self, identifier):
        identifier = self._clean(identifier)
        if not identifier:
            return None
        index = self._entry("identifier", identifier)
        self._add_literal(identifier, True, index)
        return self._entries[index][2]

    # -- masking -----------------------------------------------------------------

    @staticmethod
    def _token(index):
        digits = "".join(chr(TOKEN_DIGIT_BASE + int(d)) for d in str(index))
        return f"{TOKEN_START}{digits}{TOKEN_END}"

    def _token_to_placeholder(self, match):
        index = int("".join(str(ord(ch) - TOKEN_DIGIT_BASE) for ch in match.group(1)))
        return self._entries[index][2]

    @staticmethod
    def _literal_regex(value, case_insensitive):
        pattern = re.escape(value)
        if value[0].isalnum():
            pattern = r"(?<!\w)" + pattern
        if value[-1].isalnum():
            pattern += r"(?!\w)"
        return re.compile(pattern, re.IGNORECASE if case_insensitive else 0)

    def _replace_pattern(self, text, kind, regex, known_only):
        def replace(match):
            found = match.group(0)
            if kind == "phone" and DATE_IN_PHONE_RE.search(found):
                return found
            if known_only:
                index = self._index_by_key.get((kind, self._key(kind, found)))
                if index is None:
                    return found
            else:
                index = self._entry(kind, found)
            return self._token(index)

        return regex.sub(replace, text)

    def mask(self, text):
        """``text`` with every known and every recognised value replaced."""
        if not text:
            return text or ""
        text = PRIVATE_RE.sub("", text)
        # Rule 2: known values, longest first.
        literals = sorted(self._literals, key=lambda item: (-len(item[1]), item[0]))
        for _order, value, case_insensitive, index in literals:
            regex = self._literal_regex(value, case_insensitive)
            text = regex.sub(lambda _match, i=index: self._token(i), text)
        # Rule 2: known phones and identifiers written another way (their digits).
        for kind, regex in PATTERNS:
            if kind in ("phone", "identifier"):
                text = self._replace_pattern(text, kind, regex, known_only=True)
        # Rule 3: values found by patterns, in the order of the spec.
        for kind, regex in PATTERNS:
            text = self._replace_pattern(text, kind, regex, known_only=False)
        return TOKEN_RE.sub(self._token_to_placeholder, text)

    def unmask(self, text):
        """Rule 6: each placeholder of this masker back to its value."""
        if not text:
            return text or ""
        values = {placeholder: value for _kind, value, placeholder in self._entries}

        def replace(match):
            return values.get(match.group(0), match.group(0))

        return PLACEHOLDER_RE.sub(replace, text)

    @property
    def placeholders(self):
        """``{placeholder: value}`` of everything masked so far."""
        return {placeholder: value for _kind, value, placeholder in self._entries}
