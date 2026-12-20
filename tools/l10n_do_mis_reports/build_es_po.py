#!/usr/bin/env python3
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Build l10n_do_mis_reports/i18n/es.po from the exported .pot (R46).

Template names and BS/PL/CF line labels take the Spanish of the spec's
Appendix A (the tables of generate_templates.py); the UI strings take the
translations below. DGII box labels of A-1/B-1 are Spanish already and stay
untranslated (R31). Run after exporting the .pot:

    python3 -I tools/l10n_do_mis_reports/build_es_po.py
"""

import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
I18N = os.path.join(ROOT, "l10n_do_mis_reports", "i18n")

UI = {
    "Account": "Cuenta",
    "Account Tag": "Etiqueta de cuenta",
    "Allowed Company": "Empresas permitidas",
    "Cancel": "Cancelar",
    "Company": "Empresa",
    "Comparative column": "Columna comparativa",
    "Created by": "Creado por",
    "Created on": "Creado el",
    "Display Name": "Nombre mostrado",
    "Dominican financial statements": "Estados financieros RD",
    "End date": "Fecha de cierre",
    "ID": "ID",
    "IR-2 box": "Casilla IR-2",
    "Journal": "Diario",
    "Last Updated by": "Última actualización por",
    "Last Updated on": "Última actualización el",
    "Show": "Mostrar",
    "Show account details": "Mostrar detalle por cuenta",
    "Statement": "Estado",
    "Year-end closing journal": "Diario de cierre del ejercicio",
    "Account %(account)s can go to only one box of IR-2 annex %(annex)s, but it "
    "carries the tags of boxes %(boxes)s. Remove all but one of them.": (
        "La cuenta %(account)s solo puede ir a una casilla del anexo %(annex)s del "
        "IR-2, pero lleva las etiquetas de las casillas %(boxes)s. Deje solo una."
    ),
    "Box of the IR-2 annex A-1 or B-1 that accounts with this tag go to, written "
    "'A-1 <box>' or 'B-1 <box>'.": (
        "Casilla del anexo A-1 o B-1 del IR-2 a la que van las cuentas con esta "
        "etiqueta, escrita 'A-1 <casilla>' o 'B-1 <casilla>'."
    ),
    "Entries of this journal close the fiscal year (they empty the income and "
    "expense accounts). The Dominican income statement, cash-flow statement and "
    "IR-2 annex B-1 leave them out; the balance sheet keeps them.": (
        "Los asientos de este diario cierran el ejercicio (saldan las cuentas de "
        "ingresos y gastos). El estado de resultados, el estado de flujos de "
        "efectivo y el anexo B-1 del IR-2 los excluyen; el balance los incluye."
    ),
    "Only general journals can be year-end closing journals (journal %(journal)s).": (
        "Solo los diarios generales pueden ser diarios de cierre del ejercicio "
        "(diario %(journal)s)."
    ),
    "Select company %(company)s in the company switcher first.": (
        "Seleccione primero la empresa %(company)s en el selector de empresas."
    ),
    "The Dominican financial statements need the Dominican chart of accounts. "
    "Company %(company)s does not use it.": (
        "Los estados financieros RD requieren el catálogo de cuentas dominicano. "
        "La empresa %(company)s no lo usa."
    ),
    "The Dominican financial statements need the Dominican chart of accounts. "
    "None of your companies uses it.": (
        "Los estados financieros RD requieren el catálogo de cuentas dominicano. "
        "Ninguna de sus empresas lo usa."
    ),
    "The IR-2 annexes cover a whole fiscal year: the end date must be the last "
    "day of a fiscal year of %(company)s. The nearest earlier fiscal year end is "
    "%(date)s.": (
        "Los anexos del IR-2 cubren un ejercicio completo: la fecha de cierre debe "
        "ser el último día de un ejercicio fiscal de %(company)s. El cierre de "
        "ejercicio anterior más cercano es el %(date)s."
    ),
}


def po_unquote(lines):
    return "".join(json.loads(line) for line in lines)


def po_quote(text, key):
    if len(text) < 70:
        return f"{key} {json.dumps(text, ensure_ascii=False)}\n"
    words = re.findall(r"\S+\s*", text)
    chunks, cur = [], ""
    for w in words:
        if len(cur) + len(w) > 76:
            chunks.append(cur)
            cur = ""
        cur += w
    chunks.append(cur)
    out = f'{key} ""\n'
    for c in chunks:
        out += json.dumps(c, ensure_ascii=False) + "\n"
    return out


def main():
    spec = importlib.util.spec_from_file_location(
        "generate_templates", os.path.join(HERE, "generate_templates.py")
    )
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    data = dict(generator.translations().values())
    trans = dict(UI)
    trans.update(data)
    with open(os.path.join(I18N, "l10n_do_mis_reports.pot"), encoding="utf-8") as f:
        pot = f.read()
    blocks = pot.strip("\n").split("\n\n")
    out = []
    header = blocks[0]
    header = header.replace(
        '"Language-Team: \\n"', '"Language-Team: \\n"\n"Language: es\\n"'
    )
    out.append(header)
    missing = []
    for block in blocks[1:]:
        lines = block.split("\n")
        i = next(n for n, line in enumerate(lines) if line.startswith("msgid"))
        j = next(n for n, line in enumerate(lines) if line.startswith("msgstr"))
        first = lines[i][len("msgid ") :]
        msgid = po_unquote([first] + lines[i + 1 : j])
        msgstr = trans.get(msgid, "")
        if not msgstr and "account.account.tag,name" not in block:
            if not re.match(r"^(I|II)\. |^\d+(\.\d+)?\.? ", msgid):
                missing.append(msgid)
        out.append(
            "\n".join(lines[:j]) + "\n" + po_quote(msgstr, "msgstr").rstrip("\n")
        )
    with open(os.path.join(I18N, "es.po"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(out) + "\n")
    for m in missing:
        sys.stderr.write(f"no translation: {m}\n")


if __name__ == "__main__":
    main()
