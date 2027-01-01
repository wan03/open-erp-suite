# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The Spanish catalogue of the day screen, read from i18n/es.po.

Run as a script, it writes the fixture the JavaScript unit tests use
(static/tests/helpers/catalogue_es.esm.js):

    python3 fieldservice_worker_day/tests/day_screen_catalogue.py

test_day_screen_translations fails when the fixture and es.po differ.
"""

import json
import re
from pathlib import Path

from babel.messages import pofile

MODULE_DIR = Path(__file__).resolve().parent.parent
PO_PATH = MODULE_DIR / "i18n" / "es.po"
POT_PATH = MODULE_DIR / "i18n" / "fieldservice_worker_day.pot"
FIXTURE_PATH = MODULE_DIR / "static" / "tests" / "helpers" / "catalogue_es.esm.js"
FIXTURE_START = "export const DAY_SCREEN_ES = "
JS_TERM = re.compile(r"""\b_t\(\s*"((?:[^"\\]|\\.)*)"\s*[,)]""")


def read_catalog(path):
    with open(path, "rb") as handle:
        return pofile.read_po(handle)


def javascript_catalogue():
    """{English source: Spanish} for the terms of the day screen's code."""
    return {
        message.id: message.string
        for message in read_catalog(PO_PATH)
        if message.id
        and message.string
        and any("odoo-javascript" in comment for comment in message.auto_comments)
    }


def fixture_source(catalogue):
    text = FIXTURE_PATH.read_text(encoding="utf-8")
    start = text.index(FIXTURE_START) + len(FIXTURE_START)
    end = text.index("};\n", start) + 1
    dumped = json.dumps(catalogue, indent=4, ensure_ascii=False, sort_keys=True)
    return text[:start] + dumped + text[end:]


def write_catalogue_fixture():
    FIXTURE_PATH.write_text(fixture_source(javascript_catalogue()), encoding="utf-8")


def source_terms():
    """Every literal passed to _t() in the day screen's JavaScript."""
    terms = set()
    for path in (MODULE_DIR / "static" / "src").rglob("*.js"):
        for match in JS_TERM.finditer(path.read_text(encoding="utf-8")):
            terms.add(json.loads(f'"{match.group(1)}"'))
    return terms


if __name__ == "__main__":
    write_catalogue_fixture()
