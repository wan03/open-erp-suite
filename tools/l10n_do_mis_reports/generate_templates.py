#!/usr/bin/env python3
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Generate the MIS Builder templates of l10n_do_mis_reports.

The line tables below restate Appendices A-C of specs/l10n_do_mis_reports.md.
The script turns them into MIS KPI records (XML data of the module), applying
the longest-match rule (R8) to build account domains. It also holds the Spanish
translations of the BS/PL/CF texts (R46), which build_es_po.py reads.

Run from the repository root:

    python3 -I tools/l10n_do_mis_reports/generate_templates.py

and commit the files it writes under l10n_do_mis_reports/data/.
"""

import os
import sys
from xml.sax.saxutils import escape

MODULE = "l10n_do_mis_reports"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT, MODULE, "data")

# Field that marks closing journals (R13) and move-line filter excluding them.
NO_CLOSING = "[('journal_id.l10n_do_year_end_closing', '=', False)]"
# Field of account.account.tag holding the IR-2 box (R38).
BOX_FIELD = "tag_ids.l10n_do_ir2_box"

OUTSIDE = "outside"  # pseudo-selector: accounts outside classes 1-7 (R11)
PL = "pl"  # pseudo-selector: PL accounts (Terms)

# ---------------------------------------------------------------------------
# Line tables.
# Each line is a dict:
#   id      line ID of the spec (e.g. "BS-A1", "A1-1.10")
#   kind    "h" heading, "leaf", "sub" (subtotal), "total", "check"
#   en, es  labels (es is None for DGII boxes, which are not translated)
#   sel     selectors (prefixes) of a leaf line
#   sign    +1: B or M as is; -1: negated (credit positive)
#   expr    for special leaves and totals: a formula using {line-id} references
# ---------------------------------------------------------------------------


def h(lid, en, es=None):
    return {"id": lid, "kind": "h", "en": en, "es": es}


def leaf(lid, en, es, sel, sign=1, **kw):
    d = {"id": lid, "kind": "leaf", "en": en, "es": es, "sel": sel, "sign": sign}
    d.update(kw)
    return d


def tot(lid, en, es, expr, kind="sub"):
    return {"id": lid, "kind": kind, "en": en, "es": es, "expr": expr}


def seq(prefix, first, last, sub=None):
    """'{A1-1.1} + ... + {A1-1.12}' style sums."""
    if sub is None:
        ids = [f"{prefix}{i}" for i in range(first, last + 1)]
    else:
        ids = [f"{prefix}{sub}.{i}" for i in range(first, last + 1)]
    return " + ".join("{" + i + "}" for i in ids)


BS = [
    h("BS-HA", "Assets", "Activos"),
    h("BS-HA1", "Current assets", "Activos corrientes"),
    leaf(
        "BS-A1",
        "Cash and cash equivalents",
        "Efectivo y equivalentes de efectivo",
        ["1101"],
    ),
    leaf(
        "BS-A2",
        "Short-term investments",
        "Inversiones a corto plazo",
        ["1102", "1109"],
    ),
    leaf(
        "BS-A3",
        "Trade and other receivables, net",
        "Cuentas por cobrar comerciales y otras, neto",
        ["1103", "1104"],
    ),
    leaf(
        "BS-A4",
        "Inventories, net",
        "Inventarios, neto",
        ["1105", "1106", "1107"],
    ),
    leaf(
        "BS-A5",
        "Tax credits and prepaid taxes",
        "Créditos fiscales e impuestos pagados por anticipado",
        ["1108", "11100400", "11100600"],
    ),
    leaf("BS-A6", "Prepayments", "Pagos anticipados", ["1110"]),
    leaf("BS-A7", "Other current assets", "Otros activos corrientes", ["11"]),
    tot(
        "BS-T0",
        "Total current assets",
        "Total activos corrientes",
        " + ".join(f"{{BS-A{i}}}" for i in range(1, 8)),
    ),
    h("BS-HA2", "Non-current assets", "Activos no corrientes"),
    leaf(
        "BS-A8",
        "Property, plant and equipment, net",
        "Propiedad, planta y equipo, neto",
        ["1201", "1202", "1203", "1205", "1206", "1207", "13"],
    ),
    leaf("BS-A9", "Intangible assets", "Activos intangibles", ["1204"]),
    leaf("BS-A10", "Long-term investments", "Inversiones a largo plazo", ["1208"]),
    leaf(
        "BS-A11",
        "Deferred tax assets",
        "Activos por impuesto diferido",
        ["12090100"],
    ),
    leaf("BS-A12", "Other non-current assets", "Otros activos no corrientes", ["1"]),
    tot(
        "BS-T00",
        "Total non-current assets",
        "Total activos no corrientes",
        " + ".join(f"{{BS-A{i}}}" for i in range(8, 13)),
    ),
    leaf(
        "BS-A13",
        "Balances in accounts outside the chart's classes",
        "Saldos en cuentas fuera de las clases del catálogo",
        [OUTSIDE],
    ),
    tot(
        "BS-T1",
        "Total assets",
        "Total activos",
        "{BS-T0} + {BS-T00} + {BS-A13}",
        kind="total",
    ),
    h("BS-HL", "Liabilities", "Pasivos"),
    h("BS-HL1", "Current liabilities", "Pasivos corrientes"),
    leaf(
        "BS-L1",
        "Short-term borrowings and credit cards",
        "Préstamos a corto plazo y tarjetas de crédito",
        ["21010100", "2105"],
        -1,
    ),
    leaf(
        "BS-L2",
        "Trade and other payables",
        "Cuentas por pagar comerciales y otras",
        ["2101", "21020100", "21021200"],
        -1,
    ),
    leaf(
        "BS-L3",
        "Employee benefits payable",
        "Beneficios a empleados por pagar",
        ["2102"],
        -1,
    ),
    leaf(
        "BS-L4",
        "Taxes and withholdings payable",
        "Impuestos y retenciones por pagar",
        ["2103"],
        -1,
    ),
    leaf(
        "BS-L5",
        "Short-term provisions",
        "Provisiones a corto plazo",
        ["2104"],
        -1,
    ),
    leaf(
        "BS-L9",
        "Customer advances and unidentified deposits",
        "Anticipos de clientes y depósitos por identificar",
        ["2203"],
        -1,
    ),
    leaf(
        "BS-L6",
        "Other current liabilities",
        "Otros pasivos corrientes",
        ["21"],
        -1,
    ),
    tot(
        "BS-T2",
        "Total current liabilities",
        "Total pasivos corrientes",
        " + ".join(f"{{BS-L{i}}}" for i in (1, 2, 3, 4, 5, 6, 9)),
    ),
    h("BS-HL2", "Non-current liabilities", "Pasivos no corrientes"),
    leaf("BS-L7", "Long-term borrowings", "Préstamos a largo plazo", ["2201"], -1),
    leaf(
        "BS-L8",
        "Long-term employee benefits",
        "Beneficios a empleados a largo plazo",
        ["2202"],
        -1,
    ),
    leaf(
        "BS-L10",
        "Long-term provisions",
        "Provisiones a largo plazo",
        ["2204"],
        -1,
    ),
    leaf(
        "BS-L11",
        "Other non-current liabilities",
        "Otros pasivos no corrientes",
        ["2"],
        -1,
    ),
    tot(
        "BS-T22",
        "Total non-current liabilities",
        "Total pasivos no corrientes",
        "{BS-L7} + {BS-L8} + {BS-L10} + {BS-L11}",
    ),
    tot(
        "BS-T3",
        "Total liabilities",
        "Total pasivos",
        "{BS-T2} + {BS-T22}",
    ),
    h("BS-HE", "Equity", "Patrimonio"),
    leaf("BS-E1", "Share capital", "Capital social", ["3101"], -1),
    leaf("BS-E2", "Revaluation surplus", "Superávit por revaluación", ["3102"], -1),
    leaf("BS-E3", "Legal reserve", "Reserva legal", ["3201"], -1),
    leaf(
        "BS-E4",
        "Other reserves and equity items",
        "Otras reservas y partidas de patrimonio",
        ["3"],
        -1,
    ),
    # R18: -(B(3301 u 7101) + U(PL))
    leaf(
        "BS-E5",
        "Retained earnings",
        "Resultados acumulados",
        ["3301", "7101"],
        -1,
        pl_mode="u",
    ),
    # R18: -(B(3302) + Y(PL)), closing journals included
    leaf(
        "BS-E6",
        "Profit (loss) for the year",
        "Resultado del ejercicio",
        ["3302"],
        -1,
        pl_mode="e",
    ),
    tot(
        "BS-T5",
        "Total equity",
        "Total patrimonio",
        " + ".join(f"{{BS-E{i}}}" for i in range(1, 7)),
    ),
    tot(
        "BS-T6",
        "Total liabilities and equity",
        "Total pasivos y patrimonio",
        "{BS-T3} + {BS-T5}",
        kind="total",
    ),
    tot(
        "BS-CHK",
        "Difference (assets − liabilities and equity)",
        "Diferencia (activos − pasivos y patrimonio)",
        "{BS-T1} - {BS-T6}",
        kind="check",
    ),
]

PLT = [
    leaf(
        "PL-I1",
        "Sales of goods and services",
        "Ventas de bienes y servicios",
        ["41"],
        -1,
    ),
    leaf(
        "PL-I2",
        "Sales returns and discounts",
        "Devoluciones y descuentos sobre ventas",
        ["4103", "4104"],
        -1,
    ),
    tot(
        "PL-I3",
        "Revenue, net",
        "Ingresos de actividades ordinarias, netos",
        "{PL-I1} + {PL-I2}",
    ),
    leaf("PL-C1", "Cost of sales", "Costo de ventas", ["5"]),
    tot("PL-GP", "Gross profit", "Utilidad bruta", "{PL-I3} - {PL-C1}"),
    h("PL-HG", "Operating expenses", "Gastos de operación"),
    leaf("PL-G1", "Personnel expenses", "Gastos de personal", ["6101"]),
    leaf(
        "PL-G2",
        "General and administrative expenses",
        "Gastos generales y de administración",
        ["6102"],
    ),
    leaf(
        "PL-G3",
        "Professional fees and contracted services",
        "Honorarios y servicios contratados",
        ["6103"],
    ),
    leaf(
        "PL-G4",
        "Depreciation and amortisation",
        "Depreciación y amortización",
        ["6104"],
    ),
    leaf("PL-G5", "Repairs and maintenance", "Reparaciones y mantenimiento", ["6105"]),
    leaf(
        "PL-G6",
        "Representation, advertising and promotion",
        "Representación, publicidad y promoción",
        ["6106"],
    ),
    leaf("PL-G7", "Other operating expenses", "Otros gastos de operación", ["6"]),
    tot(
        "PL-GT",
        "Total operating expenses",
        "Total gastos de operación",
        " + ".join(f"{{PL-G{i}}}" for i in range(1, 8)),
    ),
    tot("PL-OP", "Operating result", "Resultado de operación", "{PL-GP} - {PL-GT}"),
    leaf("PL-F1", "Finance income", "Ingresos financieros", ["4201", "4203"], -1),
    leaf("PL-F2", "Finance costs", "Costos financieros", ["6107"]),
    leaf("PL-O1", "Other income", "Otros ingresos", ["4"], -1),
    leaf("PL-O2", "Other expenses", "Otros gastos", ["6108", "7"]),
    tot(
        "PL-R7",
        "Result before income tax",
        "Resultado antes de impuesto sobre la renta",
        "{PL-OP} + {PL-F1} - {PL-F2} + {PL-O1} - {PL-O2}",
    ),
    leaf("PL-T1", "Income tax", "Impuesto sobre la renta", ["7102"]),
    tot(
        "PL-R8",
        "Result for the period",
        "Resultado del período",
        "{PL-R7} - {PL-T1}",
        kind="total",
    ),
]

CF = [
    h("CF-HO", "Operating activities", "Actividades de operación"),
    # R28: -M(PL accounts)
    leaf(
        "CF-O1",
        "Result for the period",
        "Resultado del período",
        [],
        -1,
        pl_mode="p",
    ),
    leaf(
        "CF-O2",
        "Depreciation, amortisation and impairment",
        "Depreciación, amortización y deterioro",
        ["1202", "1203", "1206", "1207"],
        -1,
    ),
    leaf(
        "CF-O3",
        "(Increase) decrease in receivables",
        "(Aumento) disminución en cuentas por cobrar",
        ["1103", "1104"],
        -1,
    ),
    leaf(
        "CF-O4",
        "(Increase) decrease in inventories",
        "(Aumento) disminución en inventarios",
        ["1105", "1106", "1107"],
        -1,
    ),
    leaf(
        "CF-O5",
        "(Increase) decrease in tax credits and prepayments",
        "(Aumento) disminución en créditos fiscales y pagos anticipados",
        ["1108", "1110"],
        -1,
    ),
    leaf(
        "CF-O6",
        "(Increase) decrease in other current assets",
        "(Aumento) disminución en otros activos corrientes",
        ["11"],
        -1,
    ),
    leaf(
        "CF-O7",
        "Increase (decrease) in trade and other payables",
        "Aumento (disminución) en cuentas por pagar comerciales y otras",
        ["2101", "21021200"],
        -1,
    ),
    leaf(
        "CF-O8",
        "Increase (decrease) in employee benefits payable",
        "Aumento (disminución) en beneficios a empleados",
        ["2102", "2202"],
        -1,
    ),
    leaf(
        "CF-O9",
        "Increase (decrease) in taxes and withholdings payable",
        "Aumento (disminución) en impuestos y retenciones por pagar",
        ["2103"],
        -1,
    ),
    leaf(
        "CF-O10",
        "Increase (decrease) in provisions",
        "Aumento (disminución) en provisiones",
        ["2104", "2204"],
        -1,
    ),
    leaf(
        "CF-O11",
        "Increase (decrease) in customer advances",
        "Aumento (disminución) en anticipos de clientes",
        ["2203"],
        -1,
    ),
    leaf(
        "CF-O12",
        "Increase (decrease) in other liabilities",
        "Aumento (disminución) en otros pasivos",
        ["21", "2"],
        -1,
    ),
    tot(
        "CF-OT",
        "Net cash from operating activities",
        "Efectivo neto de actividades de operación",
        " + ".join(f"{{CF-O{i}}}" for i in range(1, 13)),
    ),
    h("CF-HI", "Investing activities", "Actividades de inversión"),
    leaf(
        "CF-I1",
        "Property, plant and equipment",
        "Propiedad, planta y equipo",
        ["1201", "1205", "13"],
        -1,
    ),
    leaf("CF-I2", "Intangible assets", "Activos intangibles", ["1204"], -1),
    leaf("CF-I3", "Investments", "Inversiones", ["1102", "1109", "1208"], -1),
    leaf("CF-I4", "Other non-current assets", "Otros activos no corrientes", ["1"], -1),
    tot(
        "CF-IT",
        "Net cash from investing activities",
        "Efectivo neto de actividades de inversión",
        " + ".join(f"{{CF-I{i}}}" for i in range(1, 5)),
    ),
    h("CF-HF", "Financing activities", "Actividades de financiamiento"),
    leaf(
        "CF-F1",
        "Borrowings, net",
        "Préstamos obtenidos (pagados), neto",
        ["21010100", "2105", "2201"],
        -1,
    ),
    leaf(
        "CF-F2",
        "Capital contributions and other equity movements",
        "Aportes de capital y otros movimientos de patrimonio",
        ["3", "7101"],
        -1,
    ),
    leaf(
        "CF-F3",
        "Dividends and distributions of results",
        "Dividendos y distribuciones de resultados",
        ["3301", "3302", "21020100"],
        -1,
    ),
    tot(
        "CF-FT",
        "Net cash from financing activities",
        "Efectivo neto de actividades de financiamiento",
        "{CF-F1} + {CF-F2} + {CF-F3}",
    ),
    leaf(
        "CF-X1",
        "Movements in accounts outside the chart's classes",
        "Movimientos en cuentas fuera de las clases del catálogo",
        [OUTSIDE],
        -1,
    ),
    tot(
        "CF-NET",
        "Net increase (decrease) in cash and cash equivalents",
        "Aumento (disminución) neto del efectivo y equivalentes",
        "{CF-OT} + {CF-IT} + {CF-FT} + {CF-X1}",
        kind="total",
    ),
    # R27: cash balances, no closing-journal filter, accumulation None (R49)
    leaf(
        "CF-C0",
        "Cash and cash equivalents at the beginning of the period",
        "Efectivo y equivalentes al inicio del período",
        ["1101"],
        cash="bali",
    ),
    leaf(
        "CF-C1",
        "Cash and cash equivalents at the end of the period",
        "Efectivo y equivalentes al final del período",
        ["1101"],
        cash="bale",
    ),
    tot(
        "CF-CHK",
        "Difference",
        "Diferencia",
        "{CF-C0} + {CF-NET} - {CF-C1}",
        kind="check",
    ),
]

# Appendix B. DGII box names are kept in Spanish and not translated (R31, R46).
A1 = [
    h("A1-I", "I. Activos"),
    tot("A1-1", "1. Activos corrientes", None, seq("A1-", 1, 12, sub=1)),
    leaf("A1-1.1", "1.1 Cajas y bancos", None, ["1101"]),
    leaf(
        "A1-1.2",
        "1.2 Cuentas por cobrar a clientes",
        None,
        ["11030101", "11030201", "11030210"],
    ),
    leaf(
        "A1-1.3",
        "1.3 Cuentas por cobrar a relacionados",
        None,
        ["11030203", "11030204"],
    ),
    leaf("A1-1.4", "1.4 Otras cuentas por cobrar", None, ["1103"]),
    leaf(
        "A1-1.5",
        "1.5 Inventario de mercancías o productos terminados",
        None,
        ["11050100"],
    ),
    leaf("A1-1.6", "1.6 Inventario de materia prima", None, ["11050200"]),
    leaf("A1-1.7", "1.7 Inventario de productos en proceso", None, []),
    leaf("A1-1.8", "1.8 Otros inventarios", None, ["1105"]),
    leaf("A1-1.9", "1.9 Mercancías en tránsito", None, ["11050300"]),
    leaf("A1-1.10", "1.10 Gastos pagados por adelantado", None, ["1110"]),
    leaf(
        "A1-1.11",
        "1.11 Otros activos corrientes",
        None,
        ["1108", "11100600", "11"],
    ),
    leaf("A1-1.12", "1.12 Dividendos a cuenta entregados en el ejercicio", None, []),
    tot("A1-2", "2. Activos fijos", None, seq("A1-", 1, 7, sub=2)),
    leaf(
        "A1-2.1",
        "2.1 Edificaciones (categoría I)",
        None,
        ["12010102", "12010103", "12050100"],
    ),
    leaf(
        "A1-2.2",
        "2.2 Edificaciones de explotaciones agropecuarias (categoría I)",
        None,
        [],
    ),
    leaf(
        "A1-2.3",
        "2.3 Automóviles y equipos (categoría 2)",
        None,
        ["12010201", "12010202"],
    ),
    leaf(
        "A1-2.4",
        "2.4 Otros activos fijos depreciables (categoría 3)",
        None,
        ["1201", "1205"],
    ),
    leaf(
        "A1-2.5",
        "2.5 Otros activos fijos no depreciables (incluye terrenos urbanos)",
        None,
        ["12010101", "13"],
    ),
    leaf(
        "A1-2.6",
        "2.6 Otros activos fijos no depreciables (incluye terrenos rurales)",
        None,
        [],
    ),
    leaf("A1-2.7", "2.7 Revaluación de activos", None, []),
    tot("A1-3", "3. Inversiones", None, seq("A1-", 1, 3, sub=3)),
    leaf("A1-3.1", "3.1 Depósitos", None, ["11090200", "11090400"]),
    leaf("A1-3.2", "3.2 Acciones", None, ["11020100", "11090100", "12080100"]),
    leaf("A1-3.3", "3.3 Otras inversiones", None, ["1102", "1109", "1208"]),
    tot("A1-4", "4. Otros activos", None, seq("A1-", 1, 3, sub=4)),
    leaf("A1-4.1", "4.1 Otros activos no amortizables", None, ["1"]),
    leaf(
        "A1-4.2",
        "4.2 Impuesto sobre la renta diferido o anticipado",
        None,
        ["12090100", "12090300", "11100400"],
    ),
    leaf(
        "A1-4.3",
        "4.3 Otros activos amortizables",
        None,
        ["1204", "12090200", "12010104"],
    ),
    tot("A1-5", "5. Provisiones para riesgos y gastos", None, seq("A1-", 1, 7, sub=5)),
    leaf(
        "A1-5.1",
        "5.1 Depreciación acumulada activos fijos (categoría I)",
        None,
        ["12020100", "12060100"],
    ),
    leaf(
        "A1-5.2",
        "5.2 Depreciación acumulada activos fijos edificaciones agropecuarias "
        "(categoría I)",
        None,
        [],
    ),
    leaf(
        "A1-5.3",
        "5.3 Depreciación acumulada activos fijos (categoría 2)",
        None,
        ["12020200", "12020300"],
    ),
    leaf(
        "A1-5.4",
        "5.4 Depreciación acumulada activos fijos (categoría 3)",
        None,
        ["1202", "1206"],
    ),
    leaf("A1-5.5", "5.5 Para cuentas incobrables", None, ["1104"]),
    leaf("A1-5.6", "5.6 Provisión de inventario", None, ["1106", "1107"]),
    leaf("A1-5.7", "5.7 Otras provisiones", None, ["1203", "1207"]),
    tot(
        "A1-6",
        "6. Total activos",
        None,
        "{A1-1} + {A1-2} + {A1-3} + {A1-4} + {A1-5}",
        kind="total",
    ),
    h("A1-II", "II. Pasivos y patrimonio"),
    tot("A1-7", "7. Acreedores a corto plazo", None, seq("A1-", 1, 6, sub=7)),
    leaf("A1-7.1", "7.1 Préstamos", None, ["21010100", "2105"], -1),
    leaf(
        "A1-7.2",
        "7.2 Cuentas por pagar",
        None,
        ["21010200", "21010300", "21021200"],
        -1,
    ),
    leaf("A1-7.3", "7.3 Impuestos por pagar", None, ["2103"], -1),
    leaf("A1-7.4", "7.4 Otras cuentas por pagar", None, ["21"], -1),
    leaf("A1-7.5", "7.5 Cobros anticipados", None, ["2203"], -1),
    leaf("A1-7.6", "7.6 Aportes para futura capitalización", None, [], -1),
    tot("A1-8", "8. Acreedores a largo plazo", None, seq("A1-", 1, 8, sub=8)),
    leaf("A1-8.1", "8.1 Préstamos hipotecarios", None, ["22010200"], -1),
    leaf(
        "A1-8.2",
        "8.2 Préstamos comerciales con instituciones financieras locales",
        None,
        ["2201"],
        -1,
    ),
    leaf(
        "A1-8.3",
        "8.3 Préstamos comerciales con instituciones financieras del exterior",
        None,
        [],
        -1,
    ),
    leaf(
        "A1-8.4",
        "8.4 Préstamos con entidades relacionadas locales",
        None,
        [],
        -1,
    ),
    leaf(
        "A1-8.5",
        "8.5 Préstamos con entidades relacionadas del exterior",
        None,
        [],
        -1,
    ),
    leaf(
        "A1-8.6",
        "8.6 Préstamos con entidades acogidas a regímenes especiales",
        None,
        [],
        -1,
    ),
    leaf(
        "A1-8.7",
        "8.7 Préstamos con organismos internacionales",
        None,
        [],
        -1,
    ),
    leaf("A1-8.8", "8.8 Préstamos con accionistas", None, ["22012300"], -1),
    leaf("A1-9", "9. Otros pasivos", None, ["2"], -1, style="box_total"),
    tot("A1-10", "10. Patrimonio", None, seq("A1-", 1, 6, sub=10)),
    leaf("A1-10.1", "10.1 Capital suscrito y pagado", None, ["3101"], -1),
    leaf("A1-10.2", "10.2 Reserva legal", None, ["3201"], -1),
    leaf("A1-10.3", "10.3 Superávit revaluación de activos", None, ["3102"], -1),
    # R34: -(B(3301 u 7101) + U(PL)), tagged accounts' -B added
    leaf(
        "A1-10.4",
        "10.4 Beneficios (pérdidas) de ejercicios anteriores",
        None,
        ["3301", "7101"],
        -1,
        pl_mode="u",
    ),
    # R34: -(B(3302) + Y(PL)), tagged accounts' -B added
    leaf(
        "A1-10.5",
        "10.5 Beneficio (pérdida) del ejercicio actual",
        None,
        ["3302"],
        -1,
        pl_mode="e",
    ),
    leaf("A1-10.6", "10.6 Otras reservas", None, ["3"], -1),
    tot(
        "A1-11",
        "11. Total pasivos y patrimonio",
        None,
        "{A1-7} + {A1-8} + {A1-9} + {A1-10}",
        kind="total",
    ),
    leaf(
        "A1-X1",
        "Outside accounts (not in the annex)",
        "Cuentas fuera del catálogo (no forman parte del anexo)",
        [OUTSIDE],
        not_box=True,
    ),
    tot(
        "A1-X2",
        "Difference (6 − 11)",
        "Diferencia (6 − 11)",
        "{A1-6} - {A1-11}",
        kind="check",
    ),
]

# Appendix C.
B1 = [
    h("B1-I", "I. Ingresos"),
    tot("B1-1", "1. Ingresos de operaciones netos", None, seq("B1-", 1, 5, sub=1)),
    leaf("B1-1.1", "1.1 Ingresos ventas locales", None, ["4101", "4102"], -1),
    leaf("B1-1.2", "1.2 Ingresos exportaciones", None, ["41010200", "41020200"], -1),
    leaf("B1-1.3", "1.3 Devoluciones s/venta (-)", None, ["4103"], -1),
    leaf("B1-1.4", "1.4 Descuento s/venta (-)", None, ["4104"], -1),
    leaf("B1-1.5", "1.5 Otros ingresos", None, ["41"], -1),
    tot("B1-2", "2. Ingresos financieros", None, seq("B1-", 1, 6, sub=2)),
    leaf(
        "B1-2.1",
        "2.1 Intereses percibidos por inversiones financieras en instituciones "
        "reguladas por las autoridades monetarias",
        None,
        ["42010100", "42010200"],
        -1,
    ),
    leaf(
        "B1-2.2",
        "2.2 Intereses percibidos por inversiones financieras de instituciones no "
        "reguladas por las autoridades monetarias",
        None,
        [],
        -1,
    ),
    leaf("B1-2.3", "2.3 Por dividendos", None, ["4203"], -1),
    leaf(
        "B1-2.4",
        "2.4 Intereses por préstamos con entidades relacionadas",
        None,
        [],
        -1,
    ),
    leaf(
        "B1-2.5",
        "2.5 Intereses por préstamos con entidades no relacionadas",
        None,
        ["42010300"],
        -1,
    ),
    leaf("B1-2.6", "2.6 Otros ingresos financieros", None, ["4201"], -1),
    tot("B1-3", "3. Ingresos extraordinarios", None, seq("B1-", 1, 5, sub=3)),
    leaf("B1-3.1", "3.1 Por ventas de activos depreciables", None, ["4202"], -1),
    leaf("B1-3.2", "3.2 Por ventas de bienes de capital", None, [], -1),
    leaf("B1-3.3", "3.3 Por diferencias positivas cambiarias", None, ["42040100"], -1),
    leaf("B1-3.4", "3.4 Ingresos correspondientes a otros ejercicios", None, [], -1),
    leaf("B1-3.5", "3.5 Otros ingresos extraordinarios", None, ["4"], -1),
    tot("B1-4", "4. Total", None, "{B1-1} + {B1-2} + {B1-3}", kind="total"),
    h("B1-II", "II. Costos y gastos de operaciones"),
    # R37: accounting cost of sales; DGII fills the box from annex D box 39
    leaf("B1-5", "5. Costo de venta", None, ["5"], style="box_total"),
    tot("B1-6", "6. Gastos de personal", None, seq("B1-", 1, 7, sub=6)),
    leaf(
        "B1-6.1",
        "6.1 Sueldos y salarios",
        None,
        [
            "61010100",
            "61010200",
            "61010400",
            "61010500",
            "61010600",
            "61010800",
            "61011200",
            "61011300",
        ],
    ),
    leaf("B1-6.2", "6.2 Retribuciones complementarias", None, ["61010300"]),
    leaf("B1-6.3", "6.3 Seguros", None, ["61010202", "61010203", "61010204"]),
    leaf(
        "B1-6.4",
        "6.4 Aportación seguridad social",
        None,
        ["61010102", "61010103", "61010104", "61010201"],
    ),
    leaf("B1-6.5", "6.5 Aporte INFOTEP", None, ["61010205"]),
    leaf("B1-6.6", "6.6 Otros gastos de personal", None, ["6101"]),
    leaf("B1-6.7", "6.7 ITBIS pagado en proporcionalidad", None, []),
    tot(
        "B1-7",
        "7. Gastos por trabajos, suministros y servicios",
        None,
        seq("B1-", 1, 8, sub=7),
    ),
    leaf(
        "B1-7.1",
        "7.1 Honorarios por servicios profesionales (personas físicas)",
        None,
        ["610301"],
    ),
    leaf(
        "B1-7.2",
        "7.2 Honorarios por servicios profesionales (personas morales)",
        None,
        ["610302"],
    ),
    leaf(
        "B1-7.3",
        "7.3 Honorarios por servicios del exterior (Ley No. 392-07)",
        None,
        [],
    ),
    leaf(
        "B1-7.4",
        "7.4 Honorarios por servicios del exterior (personas físicas y morales)",
        None,
        ["610303"],
    ),
    leaf(
        "B1-7.5",
        "7.5 Seguridad, mensajería, transportes y otros servicios (personas físicas)",
        None,
        ["61030108", "61030109", "61030110"],
    ),
    leaf(
        "B1-7.6",
        "7.6 Seguridad, mensajería, transportes y otros servicios (personas morales)",
        None,
        ["61030208", "61030209", "61030210", "61021200", "61021300"],
    ),
    leaf(
        "B1-7.7",
        "7.7 Otros gastos por trabajos, suministros y servicios",
        None,
        ["6102", "6103"],
    ),
    leaf("B1-7.8", "7.8 ITBIS pagado en proporcionalidad", None, []),
    tot("B1-8", "8. Arrendamientos", None, seq("B1-", 1, 4, sub=8)),
    leaf("B1-8.1", "8.1 De inmuebles (a personas físicas)", None, []),
    leaf("B1-8.2", "8.2 De inmuebles (a personas morales)", None, []),
    leaf("B1-8.3", "8.3 Otros arrendamientos", None, ["61020800"]),
    leaf("B1-8.4", "8.4 ITBIS pagado en proporcionalidad", None, []),
    tot("B1-9", "9. Gastos de activos fijos", None, seq("B1-", 1, 9, sub=9)),
    leaf(
        "B1-9.1",
        "9.1 Depreciación de activos fijos (categoría 1)",
        None,
        ["61040100"],
    ),
    leaf(
        "B1-9.2",
        "9.2 Depreciación de activos fijos (categoría 2)",
        None,
        ["61040200", "61040300"],
    ),
    # Q3 default: 61040600 falls here through the residual 6104
    leaf(
        "B1-9.3",
        "9.3 Depreciación de activos fijos (categoría 3)",
        None,
        ["6104"],
    ),
    leaf(
        "B1-9.4",
        "9.4 Reparaciones de activos fijos (categoría 1)",
        None,
        ["61050100"],
    ),
    leaf(
        "B1-9.5",
        "9.5 Reparaciones de activos fijos (categoría 2 y 3)",
        None,
        ["6105"],
    ),
    leaf(
        "B1-9.6",
        "9.6 Mantenimiento de los activos fijos",
        None,
        ["61030104", "61030105", "61030106", "61030204", "61030205", "61030206"],
    ),
    leaf("B1-9.7", "9.7 Amortización bienes intangibles", None, []),
    leaf("B1-9.8", "9.8 Amortización mejoras en propiedades arrendadas", None, []),
    leaf("B1-9.9", "9.9 ITBIS pagado en proporcionalidad", None, []),
    tot("B1-10", "10. Gastos de representación", None, seq("B1-", 1, 8, sub=10)),
    leaf("B1-10.1", "10.1 Relaciones públicas", None, ["61060100"]),
    leaf("B1-10.2", "10.2 Publicidad", None, ["61060200"]),
    leaf("B1-10.3", "10.3 Viajes", None, ["61060300", "61021500"]),
    leaf("B1-10.4", "10.4 Donaciones", None, ["61060400"]),
    leaf(
        "B1-10.5",
        "10.5 Donaciones a Proindustria (Ley No. 392-07)",
        None,
        ["61060500"],
    ),
    leaf("B1-10.6", "10.6 Otros gastos de representación", None, ["6106"]),
    leaf("B1-10.7", "10.7 Promociones", None, ["61060600"]),
    leaf("B1-10.8", "10.8 ITBIS pagado en proporcionalidad", None, []),
    tot(
        "B1-11",
        "11. Otras deducciones admitidas",
        None,
        "{B1-11.1} + {B1-11.2} + {B1-11.4}",
    ),
    leaf("B1-11.1", "11.1 Primas de seguros", None, ["61020600", "61021100"]),
    leaf("B1-11.2", "11.2 Cuotas y otras contribuciones", None, ["61021400"]),
    leaf("B1-11.4", "11.4 Destrucción de inventario autorizado por DGII", None, []),
    tot("B1-12", "12. Gastos financieros", None, seq("B1-", 1, 10, sub=12)),
    leaf(
        "B1-12.1",
        "12.1 Por préstamos con instituciones financieras locales",
        None,
        ["61070100", "61070300"],
    ),
    leaf("B1-12.2", "12.2 Por préstamos con entidades del exterior", None, []),
    leaf(
        "B1-12.3",
        "12.3 Por préstamos con entidades relacionadas locales",
        None,
        [],
    ),
    leaf(
        "B1-12.4",
        "12.4 Por préstamos con entidades relacionadas del exterior",
        None,
        [],
    ),
    leaf("B1-12.5", "12.5 Por préstamos con personas físicas", None, []),
    leaf(
        "B1-12.6",
        "12.6 Por préstamos con personas físicas relacionadas locales",
        None,
        [],
    ),
    leaf(
        "B1-12.7",
        "12.7 Por préstamos con personas físicas relacionadas en el exterior",
        None,
        [],
    ),
    leaf(
        "B1-12.8",
        "12.8 Por retención de impuesto a la emisión de cheques y pagos por "
        "transferencias electrónicas (.0020)",
        None,
        ["61070200"],
    ),
    leaf(
        "B1-12.9",
        "12.9 Por préstamos con entidades acogidas a regímenes especiales",
        None,
        [],
    ),
    leaf("B1-12.10", "12.10 Otros gastos financieros", None, ["6107"]),
    tot("B1-13", "13. Gastos extraordinarios", None, seq("B1-", 1, 8, sub=13)),
    leaf(
        "B1-13.1",
        "13.1 Por pérdidas en ventas de activos depreciables",
        None,
        ["61080200"],
    ),
    leaf("B1-13.2", "13.2 Por pérdidas en ventas de bienes de capital", None, []),
    leaf("B1-13.3", "13.3 Pérdidas por cuentas incobrables", None, ["61080300"]),
    leaf("B1-13.4", "13.4 Provisión cuentas incobrables", None, []),
    leaf(
        "B1-13.5",
        "13.5 Por diferencias negativas cambiarias",
        None,
        ["61070800"],
    ),
    leaf("B1-13.6", "13.6 Otros gastos extraordinarios", None, ["6", "7"]),
    leaf("B1-13.7", "13.7 Provisión de inventario", None, []),
    leaf("B1-13.8", "13.8 Otras provisiones", None, []),
    tot(
        "B1-14",
        "14. Beneficio (pérdida) del ejerc. antes de imp. sobre la renta",
        None,
        "{B1-4} - " + " - ".join(f"{{B1-{i}}}" for i in range(5, 14)),
        kind="total",
    ),
    tot(
        "B1-15",
        "15. Total",
        None,
        " + ".join(f"{{B1-{i}}}" for i in range(5, 15)),
        kind="total",
    ),
    # Q4 default: 7102 is income tax, below box 14
    leaf(
        "B1-X1",
        "Income tax expense (not in annex B-1)",
        "Gasto de impuesto sobre la renta (no forma parte del anexo B-1)",
        ["7102"],
        not_box=True,
    ),
    tot(
        "B1-X2",
        "Net result",
        "Resultado neto",
        "{B1-14} - {B1-X1}",
        kind="total",
    ),
    tot(
        "B1-X3",
        "Check (4 − 15)",
        "Comprobación (4 − 15)",
        "{B1-4} - {B1-15}",
        kind="check",
    ),
]

TEMPLATES = [
    {
        "key": "BS",
        "xmlid": "mis_report_do_bs",
        "en": "DO – Statement of financial position (NIIF for SMEs)",
        "es": "RD – Estado de situación financiera (NIIF para PYMES)",
        "lines": BS,
        "balance": True,  # B(S, d), accumulation None
        "closing_filter": False,
        # selectors that take part in the longest-match rule without a line
        "pseudo": [],
        "annex": None,
    },
    {
        "key": "PL",
        "xmlid": "mis_report_do_pl",
        "en": "DO – Income statement by nature (NIIF for SMEs)",
        "es": "RD – Estado de resultados por naturaleza (NIIF para PYMES)",
        "lines": PLT,
        "balance": False,
        "closing_filter": True,
        "pseudo": ["7101"],  # not a PL account (Terms, R10)
        "annex": None,
    },
    {
        "key": "CF",
        "xmlid": "mis_report_do_cf",
        "en": "DO – Statement of cash flows, indirect method (NIIF for SMEs)",
        "es": "RD – Estado de flujos de efectivo, método indirecto (NIIF para PYMES)",
        "lines": CF,
        "balance": False,
        "closing_filter": True,
        "pseudo": [],
        "annex": None,
    },
    {
        "key": "A1",
        "xmlid": "mis_report_do_a1",
        "en": "DO – IR-2 annex A-1, balance sheet (working paper)",
        "es": "RD – IR-2 Anexo A-1, Balance general (papel de trabajo)",
        "lines": A1,
        "balance": True,
        "closing_filter": False,
        "pseudo": [],
        "annex": "A-1",
    },
    {
        "key": "B1",
        "xmlid": "mis_report_do_b1",
        "en": "DO – IR-2 annex B-1, income statement (working paper)",
        "es": "RD – IR-2 Anexo B-1, Estado de resultados (papel de trabajo)",
        "lines": B1,
        "balance": False,
        "closing_filter": True,
        "pseudo": ["7101"],
        "annex": "B-1",
    },
]

# ---------------------------------------------------------------------------
# Domain building (prefix notation, no nested brackets: MIS's expression parser
# stops an account selector at the first "]").
# ---------------------------------------------------------------------------


def d_and(*parts):
    parts = [p for p in parts if p]
    if not parts:
        return []
    out = ["'&'"] * (len(parts) - 1)
    for p in parts:
        out += p
    return out


def d_or(*parts):
    parts = [p for p in parts if p]
    out = ["'|'"] * (len(parts) - 1)
    for p in parts:
        out += p
    return out


def d_not(part):
    return ["'!'"] + part


def leafd(field, op, value):
    return [f"({field!r}, {op!r}, {value!r})"]


def code_like(prefix):
    return leafd("code", "=like", prefix + "%")


def code_not_like(prefix):
    return leafd("code", "not =like", prefix + "%")


def outside_domain():
    return d_and(*[code_not_like(str(c)) for c in range(1, 8)])


def pl_domain():
    return d_and(
        d_or(*[code_like(str(c)) for c in range(4, 8)]),
        code_not_like("7101"),
    )


def selector_domain(sel, all_selectors):
    """Longest-match domain of one selector within a template (R8)."""
    longer = sorted(
        s for s in all_selectors if s != sel and s.startswith(sel) and len(s) > len(sel)
    )
    # A longer selector that is itself under another longer one is redundant.
    longer = [s for s in longer if not any(s != o and s.startswith(o) for o in longer)]
    return d_and(code_like(sel), *[code_not_like(s) for s in longer])


def fmt(domain):
    return "[" + ", ".join(domain) + "]"


def no_box_tag(annex):
    return d_not(leafd(BOX_FIELD, "=like", annex + " %"))


def box_tag(annex, box):
    return leafd(BOX_FIELD, "=", f"{annex} {box}")


# ---------------------------------------------------------------------------


def kpi_name(lid):
    return lid.lower().replace("-", "_").replace(".", "_").replace(" ", "_")


def box_of(lid):
    return lid.split("-", 1)[1]


def build_expression(tmpl, line, all_selectors):
    annex = tmpl["annex"]
    sel_domains = []
    for sel in line["sel"]:
        if sel == OUTSIDE:
            sel_domains.append(outside_domain())
        else:
            sel_domains.append(selector_domain(sel, all_selectors))
    prefix_dom = d_or(*sel_domains) if sel_domains else []
    pl_dom = pl_domain() if line.get("pl_mode") else []
    tag_dom = []
    if annex:
        if prefix_dom:
            prefix_dom = d_and(prefix_dom, no_box_tag(annex))
        if pl_dom:
            pl_dom = d_and(pl_dom, no_box_tag(annex))
        if not line.get("not_box"):
            tag_dom = box_tag(annex, box_of(line["id"]))
    main_dom = d_or(prefix_dom, tag_dom) if (prefix_dom or tag_dom) else []

    if line.get("cash"):
        return f"{line['cash']}{fmt(main_dom)}"
    if tmpl["balance"]:
        terms = []
        if main_dom:
            terms.append(f"bale{fmt(main_dom)} + balu{fmt(main_dom)}")
        if line.get("pl_mode") == "u":
            terms.append(f"balu{fmt(pl_dom)}")
        elif line.get("pl_mode") == "e":
            terms.append(f"bale{fmt(pl_dom)}")
        body = " + ".join(terms)
    else:
        flt = NO_CLOSING if tmpl["closing_filter"] else ""
        terms = []
        if main_dom:
            terms.append(f"balp{fmt(main_dom)}{flt}")
        if line.get("pl_mode") == "p":
            terms.append(f"balp{fmt(pl_dom)}{flt}")
        body = " + ".join(terms)
    if not body:
        return "AccountingNone"
    if line["sign"] < 0:
        return f"-({body})"
    return body


def expand_to_leaves(expr, lines_by_id):
    """Replace references to total lines by their own formula, recursively.

    Check lines use it: MIS evaluates a line's style expression even when the
    line could not be computed yet (a total listed above the boxes it sums), and
    a check line made of leaf lines only is computed in MIS's first pass.
    """
    out = ""
    i = 0
    while i < len(expr):
        if expr[i] == "{":
            j = expr.index("}", i)
            ref = lines_by_id[expr[i + 1 : j]]
            if ref["kind"] in ("sub", "total", "check"):
                out += "(" + expand_to_leaves(ref["expr"], lines_by_id) + ")"
            else:
                out += expr[i : j + 1]
            i = j + 1
        else:
            out += expr[i]
            i += 1
    return out


def total_expression(line, lines_by_id=None):
    expr = line["expr"]
    if lines_by_id is not None:
        expr = expand_to_leaves(expr, lines_by_id)
    out = ""
    i = 0
    while i < len(expr):
        if expr[i] == "{":
            j = expr.index("}", i)
            out += kpi_name(expr[i + 1 : j])
            i = j + 1
        else:
            out += expr[i]
            i += 1
    return out


STYLES = [
    # xmlid, name, props
    (
        "style_heading",
        "DO statements – section heading",
        {"font_weight": "bold", "indent_level": 0},
    ),
    (
        "style_leaf",
        "DO statements – leaf",
        {"font_weight": "nornal", "indent_level": 1, "hide_empty": True},
    ),
    (
        "style_box",
        "DO statements – IR-2 box",
        {"font_weight": "nornal", "indent_level": 1, "hide_empty": False},
    ),
    (
        "style_subtotal",
        "DO statements – subtotal",
        {"font_weight": "bold", "indent_level": 0, "hide_empty": False},
    ),
    (
        "style_total",
        "DO statements – total",
        {
            "font_weight": "bold",
            "font_size": "large",
            "indent_level": 0,
            "hide_empty": False,
        },
    ),
    (
        "style_check",
        "DO statements – check",
        {"font_style": "italic", "indent_level": 0, "hide_empty": False},
    ),
    (
        "style_check_alert",
        "DO statements – check, not zero",
        {"font_weight": "bold", "color": "#FF0000"},
    ),
    (
        "style_detail",
        "DO statements – detail",
        {"font_size": "small", "indent_level": 2},
    ),
]
CHECK_ALERT_NAME = "DO statements – check, not zero"


def style_xml():
    out = []
    for xmlid, name, props in STYLES:
        out.append(f'    <record id="{xmlid}" model="mis.report.style">')
        out.append(f'        <field name="name">{escape(name)}</field>')
        all_props = dict(props)
        all_props.setdefault("dp", 2)
        all_props.setdefault("divider", "1")
        for prop, value in all_props.items():
            out.append(f'        <field name="{prop}_inherit" eval="False" />')
            if isinstance(value, bool):
                out.append(f'        <field name="{prop}" eval="{value}" />')
            elif isinstance(value, int):
                out.append(f'        <field name="{prop}" eval="{value}" />')
            else:
                out.append(f'        <field name="{prop}">{escape(value)}</field>')
        out.append("    </record>")
    return out


def template_xml(tmpl):
    lines = tmpl["lines"]
    all_selectors = set(tmpl["pseudo"])
    for line in lines:
        if line["kind"] == "leaf":
            all_selectors.update(s for s in line["sel"] if s != OUTSIDE)
    if tmpl["key"] == "CF":
        all_selectors.add("1101")  # the cash pseudo-line (R27, A.3 notes)
    out = [
        '<?xml version="1.0" encoding="utf-8" ?>',
        "<!--",
        "    Generated by tools/l10n_do_mis_reports/generate_templates.py from",
        "    specs/l10n_do_mis_reports.md, Appendices A-C. Do not edit by hand.",
        "    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).",
        "-->",
        "<odoo>",
        f'    <record id="{tmpl["xmlid"]}" model="mis.report">',
        f'        <field name="name">{escape(tmpl["en"])}</field>',
        "    </record>",
    ]
    for n, line in enumerate(lines, start=1):
        name = kpi_name(line["id"])
        kind = line["kind"]
        out.append(f'    <record id="kpi_{name}" model="mis.report.kpi">')
        out.append(f'        <field name="report_id" ref="{tmpl["xmlid"]}" />')
        out.append(f'        <field name="name">{name}</field>')
        out.append(f'        <field name="description">{escape(line["en"])}</field>')
        out.append(f'        <field name="sequence" eval="{n * 10}" />')
        if kind == "h":
            out.append('        <field name="type">str</field>')
            out.append('        <field name="compare_method">none</field>')
            out.append('        <field name="accumulation_method">none</field>')
            out.append('        <field name="style_id" ref="style_heading" />')
            out.append("    </record>")
            continue
        out.append('        <field name="type">num</field>')
        if kind == "leaf":
            expr = build_expression(tmpl, line, all_selectors)
        elif kind == "check":
            expr = total_expression(line, {li["id"]: li for li in lines})
        else:
            expr = total_expression(line)
        out.append(f'        <field name="expression">{escape(expr)}</field>')
        if kind == "check":
            out.append('        <field name="compare_method">none</field>')
            alert = escape(repr(CHECK_ALERT_NAME))
            out.append(
                '        <field name="style_expression">'
                f"{alert} if {name} and round({name}, 2) else None</field>"
            )
        else:
            out.append('        <field name="compare_method">diff</field>')
        if tmpl["balance"] or line.get("cash"):
            acc = "none"
        else:
            acc = "sum"
        out.append(f'        <field name="accumulation_method">{acc}</field>')
        style = {
            "leaf": "style_box" if tmpl["annex"] else "style_leaf",
            "sub": "style_subtotal",
            "total": "style_total",
            "check": "style_check",
        }[kind]
        if line.get("style") == "box_total":
            style = "style_subtotal"
        out.append(f'        <field name="style_id" ref="{style}" />')
        if kind == "leaf" and expr != "AccountingNone":
            out.append('        <field name="auto_expand_accounts" eval="True" />')
            out.append(
                '        <field name="auto_expand_accounts_style_id" '
                'ref="style_detail" />'
            )
        out.append("    </record>")
    out.append("</odoo>")
    return out


def tags_xml():
    out = [
        '<?xml version="1.0" encoding="utf-8" ?>',
        "<!--",
        "    Generated by tools/l10n_do_mis_reports/generate_templates.py.",
        "    One account tag per leaf box of IR-2 annexes A-1 and B-1 (R38).",
        "    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).",
        "-->",
        "<odoo>",
    ]
    for tmpl in TEMPLATES:
        if not tmpl["annex"]:
            continue
        for line in tmpl["lines"]:
            if line["kind"] != "leaf" or line.get("not_box"):
                continue
            box = box_of(line["id"])
            xmlid = "account_tag_ir2_" + kpi_name(line["id"])
            out.append(f'    <record id="{xmlid}" model="account.account.tag">')
            out.append(f'        <field name="name">IR-2 {tmpl["annex"]} {box}</field>')
            out.append('        <field name="applicability">accounts</field>')
            out.append('        <field name="country_id" ref="base.do" />')
            out.append(
                f'        <field name="l10n_do_ir2_box">{tmpl["annex"]} {box}</field>'
            )
            out.append("    </record>")
    out.append("</odoo>")
    return out


def translations():
    """{(model, field, xmlid): (en, es)} for the texts of R46."""
    res = {}
    for tmpl in TEMPLATES:
        res[("mis.report", "name", tmpl["xmlid"])] = (tmpl["en"], tmpl["es"])
        for line in tmpl["lines"]:
            if line.get("es"):
                xmlid = "kpi_" + kpi_name(line["id"])
                res[("mis.report.kpi", "description", xmlid)] = (
                    line["en"],
                    line["es"],
                )
    return res


def wrap_field(line, width=88):
    """Lay out a long <field> element the way prettier's XML plugin does."""
    if len(line) <= width or not line.lstrip().startswith("<field name="):
        return line
    indent = line[: len(line) - len(line.lstrip())]
    head, rest = line.lstrip().split(">", 1)
    attr = head[len("<field ") :]
    return f"{indent}<field\n{indent}    {attr}\n{indent}>{rest}"


def main():
    def write(name, lines):
        lines = [wrap_field(line) for line in lines]
        path = os.path.join(OUT_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        sys.stdout.write(f"wrote {os.path.relpath(path, ROOT)}\n")

    style = [
        '<?xml version="1.0" encoding="utf-8" ?>',
        "<!--",
        "    Generated by tools/l10n_do_mis_reports/generate_templates.py (R48).",
        "    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).",
        "-->",
        "<odoo>",
        *style_xml(),
        "</odoo>",
    ]
    write("mis_report_style.xml", style)
    write("account_account_tag.xml", tags_xml())
    for tmpl in TEMPLATES:
        write(f"mis_report_{tmpl['key'].lower()}.xml", template_xml(tmpl))
    return 0


if __name__ == "__main__":
    sys.exit(main())
