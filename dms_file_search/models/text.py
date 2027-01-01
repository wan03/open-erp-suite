# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Reading plain text and matching words with or without accents (issue
#309).

Community's reader of plain text keeps only runs of ASCII characters, so
"facturación" is lost. Here a text file is decoded whole: UTF-8 first, then
Windows-1252 (the usual encoding of Spanish files saved on Windows), then
Latin-1, which accepts any byte.

To match with and without accents, the searched words and the text are both
"folded": each accented Latin letter becomes its letter without the accent
(á → a, Ñ → N), and combining accents are dropped. The database does the
same with `translate()`, so no PostgreSQL extension is needed.
"""

import codecs
import unicodedata

# Extensions of files read as plain text even when their content does not
# say so (a Windows-1252 file is not recognised as text without libmagic).
TEXT_EXTENSIONS = frozenset(
    {"txt", "text", "csv", "tsv", "md", "log", "json", "xml", "html", "htm"}
)


def _build_fold_table():
    accented, plain = [], []
    for code in range(0x00C0, 0x0250):
        char = chr(code)
        base = unicodedata.normalize("NFD", char)[0]
        if base != char and base.isascii() and base.isalpha():
            accented.append(char)
            plain.append(base)
    marks = [chr(code) for code in range(0x0300, 0x0370)]
    return "".join(accented), "".join(plain), "".join(marks)


ACCENTED, PLAIN, MARKS = _build_fold_table()
_FOLD = str.maketrans(ACCENTED, PLAIN, MARKS)


def fold(text):
    """`text` without accents."""
    return text.translate(_FOLD)


def fold_with_positions(text):
    """`text` without accents, and for each of its characters the position
    of the character it comes from in `text`."""
    folded, positions = [], []
    for index, char in enumerate(text):
        new = char.translate(_FOLD)
        if new:
            folded.append(new)
            positions.append(index)
    return "".join(folded), positions


def is_text_file(mimetype, extension):
    return bool(
        (mimetype and mimetype.startswith("text/"))
        or (extension and extension.lower().lstrip(".") in TEXT_EXTENSIONS)
    )


def decode_text(data):
    """The text of a plain-text file, or "" when it holds none."""
    if not data:
        return ""
    text = ""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            text = data.decode("utf-16")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    else:
        if data.startswith(codecs.BOM_UTF8):
            data = data[len(codecs.BOM_UTF8) :]
        for encoding in ("utf-8", "cp1252", "latin-1"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
    text = unicodedata.normalize("NFC", text.replace("\x00", ""))
    return text if text.strip() else ""
