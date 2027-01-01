"""Text normalisation of R16 and the folding of section D.

Standard library only: the reading child process (R14) imports this module, and
it must not import Odoo.
"""

import re
import unicodedata

MULTISPACE = re.compile(" {2,}")
# R68: control characters removed from shown file names.
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Section D: accents folded one character for one character, so that positions
# in the folded text are positions in the line; ñ is kept.
FOLD = str.maketrans(
    {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
        "à": "a",
        "è": "e",
        "ì": "i",
        "ò": "o",
        "ù": "u",
    }
)


def is_space(char):
    """R16.1: tabs, non-breaking and other Unicode spaces count as a space."""
    return char.isspace() or unicodedata.category(char) == "Zs"


def normalise_page(text):
    """R16: NFKC, every kind of space to one space, runs of spaces to one,
    spaces at the ends of lines removed, empty lines removed."""
    text = unicodedata.normalize("NFKC", text or "")
    lines = []
    for raw in text.splitlines():
        line = "".join(" " if is_space(char) else char for char in raw)
        line = MULTISPACE.sub(" ", line).strip(" ")
        if line:
            lines.append(line)
    return lines


def meaningful_chars(pages):
    """R16: characters other than spaces on every page together."""
    return sum(len(line.replace(" ", "")) for lines in pages for line in lines)


def fold(text):
    """Section D: case and accents folded; the length stays the same."""
    return "".join(
        lower if len(lower := char.lower()) == 1 else char for char in text or ""
    ).translate(FOLD)


def clean_name(name, limit=255):
    """R68: a label, never a path."""
    return CONTROL.sub("", name or "")[:limit]
