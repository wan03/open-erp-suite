# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import string
import unicodedata

STRIP = string.whitespace + string.punctuation + "¡¿«»“”‘’…"


def normalize_keyword(text):
    """R36: compare ignoring case, accents and surrounding spaces and
    punctuation."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return plain.strip(STRIP).casefold()
