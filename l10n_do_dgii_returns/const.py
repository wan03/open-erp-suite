"""Layouts of DGII's IT-1 (with Anexo A) and IR-17 (with R9C) returns.

Spec: specs/l10n_do_dgii_returns.md, Appendices A, B and D. Box numbers, DGII's
Spanish names (shortened), formulas and rates come from the spec; English labels are
our own words. A new DGII form adds a layout here (R3).
"""
# The labels below are module-level constants translated lazily with _lt; there is no
# environment at import time, so pylint-odoo's prefer-env-translation does not apply.
# pylint: disable=prefer-env-translation

from decimal import Decimal

from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

KINDS = [("it1", "IT-1 (ITBIS)"), ("ir17", "IR-17 (other ISR withholdings)")]
STATES = [
    ("draft", "Draft"),
    ("computed", "Computed"),
    ("filed", "Filed"),
    ("closed", "Closed"),
]
BOX_KINDS = [("computed", "Computed"), ("derived", "Derived"), ("manual", "Manual")]
COLUMNS = [
    ("goods", "Local goods"),
    ("services", "Services"),
    ("imports", "Imports"),
    ("total", "Total"),
]
IX_COLUMNS = ("goods", "services", "imports")
SEVERITIES = [("warning", "Warning"), ("error", "Error")]
ENTRY_SIGNS = [("positive", "Positive (Anexo 9)"), ("negative", "Negative (Anexo 10)")]
# R30: the IT-1 boxes a manual other operation may belong to.
ENTRY_CLASSES = [
    ("2", "IT-1 2 - Exports of goods"),
    ("3", "IT-1 3 - Exports of services"),
    ("4", "IT-1 4 - Exempt local sales"),
    ("5", "IT-1 5 - Exempt by destination"),
    ("8", "IT-1 8 - Exempt goods (Art. 343 III-IV)"),
    ("11", "IT-1 11 - Taxed at 18 %"),
    ("12", "IT-1 12 - Taxed at 16 %"),
    ("13", "IT-1 13 - Taxed at 9 %"),
    ("14", "IT-1 14 - Taxed at 8 %"),
    ("15", "IT-1 15 - Sale of depreciable assets"),
]

# R3: (kind, layout, first period, last period or None)
LAYOUTS = [
    ("it1", "2020", "202001", None),
    ("ir17", "2025", "202506", "202606"),
    ("ir17", "2026", "202607", None),
]
FIRST_PERIOD = {"it1": "202001", "ir17": "202506"}
# R7: due day of the month after the period.
DUE_DAY = {"it1": 20, "ir17": 10}

# ---------------------------------------------------------------------------
# Tax attributes (section D)
# ---------------------------------------------------------------------------

# R23
SALES_CLASSES = [
    ("18", "Taxed at 18 %"),
    ("16", "Taxed at 16 %"),
    ("9", "Taxed at 9 %"),
    ("8", "Taxed at 8 %"),
    ("exempt", "Exempt local sales (Art. 343-344)"),
    ("zero_rated", "Exempt goods (Art. 343 III-IV)"),
    ("construction_10", "Construction: ITBIS on 10 % (Norma 07-07)"),
]
SALES_CLASS_BY_PERCENT = {18.0: "18", 16.0: "16", 9.0: "9", 8.0: "8", 0.0: "exempt"}
# R39.5: IT-1 box of each class.
SALES_CLASS_BOX = {
    "18": 11,
    "16": 12,
    "9": 13,
    "8": 14,
    "exempt": 4,
    "zero_rated": 8,
}
# R41: rate of the IT-1 classes 11-15 (and of R30 entries, R56).
CLASS_RATES = {
    11: Decimal("0.18"),
    12: Decimal("0.16"),
    13: Decimal("0.09"),
    14: Decimal("0.08"),
    15: Decimal("0.18"),
}
IT1_CLASS_BOXES = (2, 3, 4, 5, 8, 11, 12, 13, 14, 15)
# R24
PURCHASE_COLUMNS = [
    ("goods", "Local goods"),
    ("services", "Services"),
    ("imports", "Imports"),
]
# R25: non-deductible reasons and deductible destinations, with their Anexo row.
PURCHASE_ROWS = [
    ("exempt_production", "Not deductible: producing exempt goods or services (45)"),
    ("fixed_assets", "Not deductible: fixed assets (46)"),
    ("other", "Not deductible: other (47)"),
    ("exported_goods", "Deductible: exported goods (49)"),
    ("taxed_goods", "Deductible: taxed goods (50)"),
    ("taxed_services", "Deductible: taxed services (51)"),
]
COST_ROWS = {"exempt_production": 45, "fixed_assets": 46, "other": 47}
DEDUCTIBLE_ROWS = {"exported_goods": 49, "taxed_goods": 50, "taxed_services": 51}
DEDUCTIBLE_DESTINATIONS = [
    (key, label) for key, label in PURCHASE_ROWS if key in DEDUCTIBLE_ROWS
]
# R26
WITHHOLDING_BOXES = [
    ("39", "39 - Services of individuals"),
    ("40", "40 - Services of non-profit entities (Norma 01-11)"),
    ("42", "42 - Services of companies (Norma 07-09)"),
    ("43", "43 - Services of companies (Normas 02-05, 07-07)"),
    ("44", "44 - Simplified regime RST, 18 %"),
    ("45", "45 - Simplified regime RST, 16 %"),
    ("47", "47 - Goods on a purchase receipt, 18 % (Norma 05-19)"),
    ("48", "48 - Goods on a purchase receipt, 16 % (Norma 05-19)"),
]
# R46, R47: section A groups: base boxes -> form box and the rate the form applies.
SECTION_A_GROUPS = [
    ((39, 40), 50, Decimal("0.18")),
    ((42,), 51, Decimal("0.18")),
    ((43,), 52, Decimal("0.054")),
    ((44,), 53, Decimal("0.18")),
    ((45,), 54, Decimal("0.16")),
    ((47,), 56, Decimal("0.18")),
    ((48,), 57, Decimal("0.16")),
]

# Appendix B.1: (line, concept, DGII name, English label, rate 2025, rate 2026)
IR17_LINES = [
    (1, "rent", "Alquileres", _lt("Rent"), "10", "15"),
    (
        2,
        "fees",
        "Honorarios por servicios independientes",
        _lt("Fees for independent services"),
        "10",
        "15",
    ),
    (3, "prizes", "Premios (Ley 253-12)", _lt("Prizes"), "25", "25"),
    (
        4,
        "property_transfer",
        "Transferencia de título y propiedades",
        _lt("Transfer of titles and property"),
        "2",
        "2",
    ),
    (5, "dividends", "Dividendos (Ley 253-12)", _lt("Dividends"), "10", "10"),
    (
        6,
        "interest_nr_company",
        "Intereses a personas jurídicas no residentes (Ley 253-12)",
        _lt("Interest to non-resident companies"),
        "10",
        "10",
    ),
    (
        7,
        "interest_nr_company_57",
        "Intereses a personas jurídicas no residentes (Ley 57-2007)",
        _lt("Interest to non-resident companies (Ley 57-2007)"),
        "5",
        "5",
    ),
    (
        8,
        "interest_nr_person",
        "Intereses a personas físicas no residentes (Ley 253-12)",
        _lt("Interest to non-resident individuals"),
        "10",
        "10",
    ),
    (
        9,
        "interest_nr_person_57",
        "Intereses a personas físicas no residentes (Leyes 57-2007 y 253-12)",
        _lt("Interest to non-resident individuals (Ley 57-2007)"),
        "5",
        "5",
    ),
    (
        10,
        "remittances",
        "Remesas al exterior (Ley 253-12)",
        _lt("Remittances abroad"),
        "27",
        "27",
    ),
    (
        11,
        "interest_nonfin_person",
        "Intereses pagados por entidades no financieras a personas físicas",
        _lt("Interest paid by non-financial entities to individuals"),
        "10",
        "10",
    ),
    (
        12,
        "state_suppliers",
        "Pagos a proveedores del Estado (Ley 253-12)",
        _lt("Payments to suppliers of the State"),
        "5",
        "5",
    ),
    (
        13,
        "phone_games",
        "Juegos telefónicos (Norma 08-2011)",
        _lt("Telephone games"),
        "5",
        "5",
    ),
    (
        14,
        "capital_gain",
        "Ganancia de capital (Norma 07-2011)",
        _lt("Capital gains"),
        "1",
        "1",
    ),
    (
        15,
        "internet_games",
        "Juegos vía internet (Ley 139-11 Art. 7)",
        _lt("Internet games"),
        "10",
        "10",
    ),
    (
        16,
        "other_income",
        "Otras rentas (Ley 11-92 Art. 309 lit. f)",
        _lt("Other income (Art. 309 f)"),
        "10",
        "15",
    ),
    (
        17,
        "other_income_art70",
        "Otras rentas (Decreto 139-98 Art. 70 lit. a y b)",
        _lt("Other income (Decreto 139-98 Art. 70)"),
        "2",
        "3",
    ),
    (
        18,
        "other_withholdings",
        "Otras retenciones (Norma 07-2007)",
        _lt("Other withholdings (Norma 07-2007)"),
        "2",
        "3",
    ),
    (
        19,
        "interest_fin_company",
        "Intereses de entidades financieras a personas jurídicas (Norma 13-2011)",
        _lt("Interest from financial entities to companies"),
        "1",
        "1",
    ),
    (
        20,
        "interest_fin_person",
        "Intereses de entidades financieras a personas físicas (Ley 253-12)",
        _lt("Interest from financial entities to individuals"),
        "10",
        "10",
    ),
    (
        21,
        "cattle",
        "Bienes de ganadería de carne bovina, proveedores informales (Norma 04-25)",
        _lt("Beef cattle from informal suppliers"),
        "1",
        "1",
    ),
    (
        22,
        "royalties_nr",
        "Regalías o derechos a no residentes (Art. 305-1, Ley 30-26)",
        _lt("Royalties to non-residents"),
        None,
        "15",
    ),
    (
        23,
        "software_nr",
        "Licencias de software, publicidad en línea, datos, a no residentes "
        "(Art. 305-2, Ley 30-26)",
        _lt("Software licences, online advertising and data, to non-residents"),
        None,
        "15",
    ),
    (
        24,
        "remittances_large",
        "Remesas al exterior (mayores a 1,000 millones, Ley 30-26)",
        _lt("Remittances abroad above 1,000 million"),
        None,
        "30",
    ),
]
IR17_CONCEPTS = [
    ("rent", "1 - Rent"),
    ("fees", "2 - Fees for independent services"),
    ("prizes", "3 - Prizes"),
    ("property_transfer", "4 - Transfer of titles and property"),
    ("dividends", "5 - Dividends"),
    ("interest_nr_company", "6 - Interest to non-resident companies"),
    ("interest_nr_company_57", "7 - Interest to non-resident companies (57-2007)"),
    ("interest_nr_person", "8 - Interest to non-resident individuals"),
    ("interest_nr_person_57", "9 - Interest to non-resident individuals (57-2007)"),
    ("remittances", "10 - Remittances abroad"),
    ("interest_nonfin_person", "11 - Interest from non-financial entities"),
    ("state_suppliers", "12 - Payments to suppliers of the State"),
    ("phone_games", "13 - Telephone games"),
    ("capital_gain", "14 - Capital gains"),
    ("internet_games", "15 - Internet games"),
    ("other_income", "16 - Other income (Art. 309 f)"),
    ("other_income_art70", "17 - Other income (Decreto 139-98 Art. 70)"),
    ("other_withholdings", "18 - Other withholdings (Norma 07-2007)"),
    ("interest_fin_company", "19 - Interest from financial entities to companies"),
    ("interest_fin_person", "20 - Interest from financial entities to individuals"),
    ("cattle", "21 - Beef cattle from informal suppliers"),
    ("royalties_nr", "22 - Royalties to non-residents (from 202607)"),
    ("software_nr", "23 - Software, online advertising, data (from 202607)"),
    ("remittances_large", "24 - Large remittances abroad (from 202607)"),
    ("treaty", "Treaty withholding (R9C)"),
]
CONCEPT_LINE = {concept: line for line, concept, *_r in IR17_LINES}
# R27: default concept from the 606 ISR withholding type.
CONCEPT_BY_ISR_TYPE = {
    "01": "rent",
    "02": "fees",
    "03": "other_income",
    "07": "state_suppliers",
    "08": "phone_games",
    "09": "cattle",
}
TREATY_COUNTRIES = [("es", "Spain"), ("ca", "Canada")]
TREATY_COUNTRY_OFFSET = {"es": 0, "ca": 17}
# Appendix D
TREATY_INCOME_TYPES = [
    ("1", _lt("Real-estate income")),
    ("2", _lt("Business profits")),
    ("3", _lt("Sea and air transport")),
    ("4", _lt("Dividends")),
    ("5", _lt("Interest")),
    ("6", _lt("Royalties")),
    ("7", _lt("Services")),
    ("8", _lt("Capital gains")),
    ("9", _lt("Dependent personal services")),
    ("10", _lt("Independent professional services")),
    ("11", _lt("Directors")),
    ("12", _lt("Artists and sportspeople")),
    ("13", _lt("Pensions and annuities")),
    ("14", _lt("Government service")),
    ("15", _lt("Students")),
    ("16", _lt("Other income")),
]
TREATY_INCOME_SELECTION = [
    ("1", "1 - Real-estate income"),
    ("2", "2 - Business profits"),
    ("3", "3 - Sea and air transport"),
    ("4", "4 - Dividends"),
    ("5", "5 - Interest"),
    ("6", "6 - Royalties"),
    ("7", "7 - Services"),
    ("8", "8 - Capital gains"),
    ("9", "9 - Dependent personal services"),
    ("10", "10 - Independent professional services"),
    ("11", "11 - Directors"),
    ("12", "12 - Artists and sportspeople"),
    ("13", "13 - Pensions and annuities"),
    ("14", "14 - Government service"),
    ("15", "15 - Students"),
    ("16", "16 - Other income"),
]
TREATY_COUNTRY_NAMES = {"es": "REINO DE ESPAÑA", "ca": "CANADÁ"}

# Appendix B.2: IR-17 totals and liquidation by meaning, with their box per layout.
# (key, DGII name, English label, kind, box 2025, box 2026)
IR17_TOTALS = [
    (
        "total_lines",
        "Total otras retenciones (líneas)",
        _lt("Total of the withholding lines"),
        "derived",
        22,
        25,
    ),
    (
        "treaty",
        "Retenciones por convenios (R9C)",
        _lt("Treaty withholdings (R9C)"),
        "derived",
        23,
        26,
    ),
    (
        "total_withholdings",
        "Total otras retenciones",
        _lt("Total other withholdings"),
        "derived",
        24,
        27,
    ),
    (
        "complementary",
        "Retribuciones complementarias (27 %)",
        _lt("Complementary benefits (27 %)"),
        "manual",
        25,
        28,
    ),
    ("tax_to_pay", "Impuesto a pagar", _lt("Tax to pay"), "derived", 26, 29),
    (
        "offsets",
        "Saldos compensables autorizados (otros impuestos)",
        _lt("Authorised offsets (other taxes)"),
        "manual",
        27,
        30,
    ),
    (
        "payments",
        "Pagos computables a cuenta",
        _lt("Payments on account"),
        "manual",
        28,
        31,
    ),
    (
        "previous_credit",
        "Saldo a favor anterior",
        _lt("Previous credit"),
        "manual",
        29,
        32,
    ),
    ("difference", "Diferencia a pagar", _lt("Difference to pay"), "derived", 30, 33),
    ("new_credit", "Nuevo saldo a favor", _lt("New credit"), "derived", 31, 34),
    ("surcharges", "Recargos", _lt("Surcharges"), "manual", 32, 35),
    (
        "interest",
        "Interés indemnizatorio",
        _lt("Compensatory interest"),
        "manual",
        33,
        36,
    ),
    ("total", "Total a pagar", _lt("Total to pay"), "derived", 34, 37),
]
COMPLEMENTARY_RATE = Decimal("0.27")

# Sections of the forms (R14): (form, first box, last box, section code).
ANEXO_SECTIONS = [
    (1, 11, "ANEXO-II"),
    (12, 19, "ANEXO-III"),
    (20, 26, "ANEXO-IV"),
    (27, 33, "ANEXO-V"),
    (34, 38, "ANEXO-VI"),
    (39, 42, "ANEXO-VII"),
    (43, 44, "ANEXO-VIII"),
    (45, 56, "ANEXO-IX"),
]
# TODO: question 1 on the issue (section boundaries of the IT-1 and IR-17 forms
# are not in the spec; only "IT-1 34 is in IT1-III" is given by test 23).
IT1_SECTIONS = [
    (1, 15, "IT1-II"),
    (16, 34, "IT1-III"),
    (35, 37, "IT1-IV"),
    (38, 38, "IT1-V"),
    (39, 60, "IT1-A"),
    (61, 63, "IT1-B"),
    (64, 68, "IT1-C"),
]
IR17_SECTION_KEYS = {
    "total_lines": "IR17-III",
    "treaty": "IR17-III",
    "total_withholdings": "IR17-III",
    "complementary": "IR17-IV",
    "tax_to_pay": "IR17-V",
    "offsets": "IR17-VI",
    "payments": "IR17-VI",
    "previous_credit": "IR17-VI",
    "difference": "IR17-VI",
    "new_credit": "IR17-VI",
    "surcharges": "IR17-VII",
    "interest": "IR17-VII",
    "total": "IR17-VIII",
}

# Appendix A.1: Anexo A. (box, DGII name, English label, kind)
ANEXO_BOXES = [
    (
        1,
        "Comprobantes válido para crédito fiscal (01 y 31)",
        _lt("Tax-credit invoices (01, 31)"),
        "computed",
    ),
    (
        2,
        "Comprobantes consumo (02 y 32)",
        _lt("Consumer invoices (02, 32)"),
        "computed",
    ),
    (
        3,
        "Comprobantes nota de débito (03 y 33)",
        _lt("Debit notes (03, 33)"),
        "computed",
    ),
    (
        4,
        "Comprobantes nota de crédito (04 y 34)",
        _lt("Credit notes (04, 34), subtracted"),
        "computed",
    ),
    (
        5,
        "Comprobantes registro único de ingresos (12)",
        _lt("Single-income records (12)"),
        "computed",
    ),
    (
        6,
        "Comprobantes registro regímenes especiales (14 y 44)",
        _lt("Special tax regimes (14, 44)"),
        "computed",
    ),
    (
        7,
        "Comprobantes gubernamentales (15 y 45)",
        _lt("Government (15, 45)"),
        "computed",
    ),
    (
        8,
        "Comprobantes para exportaciones (16 y 46)",
        _lt("Exports (16, 46)"),
        "computed",
    ),
    (9, "Otras operaciones (positivas)", _lt("Other operations, positive"), "computed"),
    (10, "Otras operaciones (negativas)", _lt("Other operations, negative"), "manual"),
    (11, "Total operaciones", _lt("Total operations"), "derived"),
    (12, "Efectivo", _lt("Cash"), "computed"),
    (13, "Cheque / transferencia", _lt("Cheque, transfer or deposit"), "computed"),
    (14, "Tarjeta débito / crédito", _lt("Debit or credit card"), "computed"),
    (15, "A crédito", _lt("Sales on credit"), "computed"),
    (16, "Bonos o certificados de regalo", _lt("Gift certificates"), "computed"),
    (17, "Permutas", _lt("Barter"), "computed"),
    (18, "Otras formas de venta", _lt("Other forms of sale"), "computed"),
    (
        19,
        "Total operaciones por tipo de venta",
        _lt("Total by payment type"),
        "derived",
    ),
    (
        20,
        "Ingresos por operaciones (no financieros)",
        _lt("Operating income"),
        "computed",
    ),
    (21, "Ingresos financieros", _lt("Financial income"), "computed"),
    (22, "Ingresos extraordinarios", _lt("Extraordinary income"), "computed"),
    (23, "Ingresos por arrendamientos", _lt("Lease income"), "computed"),
    (
        24,
        "Ingresos por ventas de activos depreciables",
        _lt("Sale of depreciable assets"),
        "computed",
    ),
    (25, "Otros ingresos", _lt("Other income"), "computed"),
    (26, "Total por tipo de ingreso", _lt("Total by income type"), "derived"),
    (
        27,
        "Pagos computables por retenciones (Norma 08-04)",
        _lt("Card acquirers' withholdings (Norma 08-04)"),
        "computed",
    ),
    (
        28,
        "Pagos computables por ventas de pasajes aéreos (BSP-IATA)",
        _lt("Air-ticket sales (BSP-IATA)"),
        "computed",
    ),
    (
        29,
        "Pagos computables por otras retenciones (Norma 02-05)",
        _lt("Other withholdings suffered (Norma 02-05)"),
        "computed",
    ),
    (
        30,
        "Pagos computables por paquetes de alojamiento y ocupación",
        _lt("Hotel packages"),
        "computed",
    ),
    (
        31,
        "Crédito por retención de entidades del Estado",
        _lt("Withholdings by State entities"),
        "computed",
    ),
    (32, "Pagos computables por ITBIS percibido", _lt("ITBIS perceived"), "computed"),
    (
        33,
        "Total pagos computables por retenciones/percepción",
        _lt("Total computable payments"),
        "derived",
    ),
    (
        34,
        "Dirección técnica (Norma 07-07 Art. 4)",
        _lt("Technical direction (Norma 07-07)"),
        "computed",
    ),
    (
        35,
        "Contrato de administración (Norma 07-07 Art. 4 ¶I)",
        _lt("Administration contracts"),
        "manual",
    ),
    (36, "Asesorías / honorarios", _lt("Advice and fees"), "manual"),
    (
        37,
        "Total operaciones constructoras",
        _lt("Total construction operations"),
        "derived",
    ),
    (
        38,
        "No sujetas a ITBIS por servicios de construcción",
        _lt("Not subject: construction services"),
        "derived",
    ),
    (39, "Ventas de bienes por comisión", _lt("Goods sold on commission"), "manual"),
    (
        40,
        "Ventas de servicios en nombre de terceros",
        _lt("Services sold on behalf of others"),
        "manual",
    ),
    (
        41,
        "Total operaciones comisionistas",
        _lt("Total commission operations"),
        "derived",
    ),
    (
        42,
        "No sujetas a ITBIS por comisiones",
        _lt("Not subject: commissions"),
        "derived",
    ),
    (
        43,
        "Notas de crédito emitidas con más de 30 días (Art. 338 CT)",
        _lt("Credit notes issued after 30 days"),
        "computed",
    ),
    (
        44,
        "Facturas en comprobantes para regímenes especiales (606)",
        _lt("Purchases on special-regime documents (606)"),
        "computed",
    ),
    (
        45,
        "No deducible: productores de bienes o servicios exentos",
        _lt("Not deductible: exempt production"),
        "computed",
    ),
    (
        46,
        "No deducible: a incluir en activos (categoría I)",
        _lt("Not deductible: fixed assets"),
        "computed",
    ),
    (47, "Otros ITBIS pagados no deducibles", _lt("Not deductible: other"), "computed"),
    (48, "Total ITBIS no deducible", _lt("Total not deductible"), "derived"),
    (
        49,
        "Deducible: producción o venta de bienes exportados",
        _lt("Deductible: exported goods"),
        "computed",
    ),
    (
        50,
        "Deducible: producción o venta de bienes gravados",
        _lt("Deductible: taxed goods"),
        "computed",
    ),
    (
        51,
        "Deducible: prestación de servicios gravados",
        _lt("Deductible: taxed services"),
        "computed",
    ),
    (
        52,
        "Total ITBIS deducible no sujeto a proporcionalidad",
        _lt("Deductible, not proportional"),
        "derived",
    ),
    (
        53,
        "ITBIS sujeto a proporcionalidad",
        _lt("Subject to proportionality"),
        "computed",
    ),
    (
        54,
        "Coeficiente de proporcionalidad",
        _lt("Proportionality coefficient (%)"),
        "derived",
    ),
    (
        55,
        "ITBIS admitido por proporcionalidad",
        _lt("Admitted by proportionality"),
        "derived",
    ),
    (56, "Total ITBIS deducible", _lt("Total deductible ITBIS"), "derived"),
]
ANEXO_TWO_AMOUNTS = (34, 35, 36, 37, 39, 40, 41)
ANEXO_QUANTITY = tuple(range(1, 12))

# Appendix A.2: IT-1 form.
IT1_BOXES = [
    (
        1,
        "Total de operaciones del periodo",
        _lt("Total operations of the period"),
        "derived",
    ),
    (2, "Exportaciones de bienes (Art. 342 CT)", _lt("Exports of goods"), "computed"),
    (
        3,
        "Exportaciones de servicios (Art. 344 CT)",
        _lt("Exports of services"),
        "computed",
    ),
    (
        4,
        "Ventas locales de bienes o servicios exentos (Art. 343, 344)",
        _lt("Exempt local sales"),
        "computed",
    ),
    (5, "Ventas exentas por destino", _lt("Exempt by destination"), "computed"),
    (
        6,
        "No sujetas por servicios de construcción",
        _lt("Not subject: construction"),
        "derived",
    ),
    (7, "No sujetas por comisiones", _lt("Not subject: commissions"), "derived"),
    (
        8,
        "Ventas locales de bienes exentos (Art. 343 ¶III–IV)",
        _lt("Exempt goods (Art. 343 III-IV)"),
        "computed",
    ),
    (
        9,
        "Total ingresos por operaciones no gravadas",
        _lt("Total untaxed operations"),
        "derived",
    ),
    (
        10,
        "Total ingresos por operaciones gravadas",
        _lt("Total taxed operations"),
        "derived",
    ),
    (11, "Operaciones gravadas al 18 %", _lt("Taxed at 18 %"), "computed"),
    (12, "Operaciones gravadas al 16 %", _lt("Taxed at 16 %"), "computed"),
    (13, "Operaciones gravadas al 9 % (Ley 690-16)", _lt("Taxed at 9 %"), "computed"),
    (14, "Operaciones gravadas al 8 % (Ley 690-16)", _lt("Taxed at 8 %"), "computed"),
    (
        15,
        "Gravadas por ventas de activos depreciables (cat. 2 y 3)",
        _lt("Taxed sales of depreciable assets"),
        "computed",
    ),
    (16, "ITBIS cobrado (18 % de 11)", _lt("ITBIS charged (18 % of 11)"), "derived"),
    (17, "ITBIS cobrado (16 % de 12)", _lt("ITBIS charged (16 % of 12)"), "derived"),
    (18, "ITBIS cobrado (9 % de 13)", _lt("ITBIS charged (9 % of 13)"), "derived"),
    (19, "ITBIS cobrado (8 % de 14)", _lt("ITBIS charged (8 % of 14)"), "derived"),
    (
        20,
        "ITBIS cobrado por ventas de activos depreciables (18 % de 15)",
        _lt("ITBIS charged on depreciable assets"),
        "derived",
    ),
    (21, "Total ITBIS cobrado", _lt("Total ITBIS charged"), "derived"),
    (
        22,
        "ITBIS pagado en compras locales",
        _lt("ITBIS paid on local purchases"),
        "derived",
    ),
    (
        23,
        "ITBIS pagado por servicios deducibles",
        _lt("ITBIS paid on services"),
        "derived",
    ),
    (24, "ITBIS pagado en importaciones", _lt("ITBIS paid on imports"), "derived"),
    (25, "Total ITBIS deducible", _lt("Total deductible ITBIS"), "derived"),
    (26, "Impuesto a pagar", _lt("Tax to pay"), "derived"),
    (27, "Saldo a favor", _lt("Credit balance"), "derived"),
    (
        28,
        "Saldos compensables autorizados y/o reembolsos",
        _lt("Authorised offsets and refunds"),
        "manual",
    ),
    (29, "Saldo a favor anterior", _lt("Previous credit"), "manual"),
    (
        30,
        "Total pagos computables por retenciones",
        _lt("Computable payments (withholdings)"),
        "derived",
    ),
    (
        31,
        "Otros pagos computables a cuenta",
        _lt("Other payments on account"),
        "manual",
    ),
    (
        32,
        "Compensaciones y/o reembolsos autorizados",
        _lt("Authorised compensations and refunds"),
        "manual",
    ),
    (33, "Diferencia a pagar", _lt("Difference to pay"), "derived"),
    (34, "Nuevo saldo a favor", _lt("New credit balance"), "derived"),
    (35, "Recargos", _lt("Surcharges"), "manual"),
    (36, "Interés indemnizatorio", _lt("Compensatory interest"), "manual"),
    (37, "Sanciones", _lt("Sanctions"), "manual"),
    (38, "Total a pagar", _lt("Total to pay"), "derived"),
    (
        39,
        "Servicios sujetos a retención personas físicas",
        _lt("Services of individuals"),
        "computed",
    ),
    (
        40,
        "Servicios sujetos a retención entidades no lucrativas (01-11)",
        _lt("Services of non-profit entities"),
        "computed",
    ),
    (
        41,
        "Total servicios personas físicas y entidades no lucrativas",
        _lt("Total individuals and non-profit"),
        "derived",
    ),
    (
        42,
        "Servicios sujetos a retención sociedades (Norma 07-09)",
        _lt("Services of companies (07-09)"),
        "computed",
    ),
    (
        43,
        "Servicios sujetos a retención sociedades (Normas 02-05, 07-07)",
        _lt("Services of companies (02-05, 07-07)"),
        "computed",
    ),
    (
        44,
        "Bienes o servicios sujetos a retención a RST (18 %)",
        _lt("Simplified regime RST (18 %)"),
        "computed",
    ),
    (
        45,
        "Bienes o servicios sujetos a retención a RST (16 %)",
        _lt("Simplified regime RST (16 %)"),
        "computed",
    ),
    (46, "Total sujetos a retención a RST", _lt("Total simplified regime"), "derived"),
    (
        47,
        "Bienes sujetos a retención de comprobante de compras (18 %)",
        _lt("Goods on purchase receipts (18 %)"),
        "computed",
    ),
    (
        48,
        "Bienes sujetos a retención de comprobante de compras (16 %)",
        _lt("Goods on purchase receipts (16 %)"),
        "computed",
    ),
    (
        49,
        "Total bienes sujetos a retención comprobante de compras",
        _lt("Total goods on purchase receipts"),
        "derived",
    ),
    (
        50,
        "ITBIS por servicios de personas físicas y no lucrativas",
        _lt("ITBIS: individuals and non-profit"),
        "derived",
    ),
    (
        51,
        "ITBIS por servicios sociedades (07-09)",
        _lt("ITBIS: companies (07-09)"),
        "derived",
    ),
    (
        52,
        "ITBIS por servicios sociedades (02-05, 07-07)",
        _lt("ITBIS: companies (02-05, 07-07)"),
        "derived",
    ),
    (53, "ITBIS retenido a RST (18 %)", _lt("ITBIS: RST (18 %)"), "derived"),
    (54, "ITBIS retenido a RST (16 %)", _lt("ITBIS: RST (16 %)"), "derived"),
    (55, "Total ITBIS retenido a RST", _lt("Total ITBIS: RST"), "derived"),
    (
        56,
        "ITBIS por bienes de comprobante de compras (18 %)",
        _lt("ITBIS: purchase receipts (18 %)"),
        "derived",
    ),
    (
        57,
        "ITBIS por bienes de comprobante de compras (16 %)",
        _lt("ITBIS: purchase receipts (16 %)"),
        "derived",
    ),
    (
        58,
        "Total por bienes de comprobante de compras",
        _lt("Total ITBIS: purchase receipts"),
        "derived",
    ),
    (59, "Total ITBIS percibido en venta", _lt("ITBIS perceived on sales"), "computed"),
    (60, "Impuesto a pagar (retenciones)", _lt("Withholdings to pay"), "derived"),
    (61, "Pagos computables a cuenta", _lt("Payments on account"), "manual"),
    (62, "Diferencia a pagar", _lt("Difference to pay"), "derived"),
    (63, "Nuevo saldo a favor", _lt("New credit balance"), "derived"),
    (64, "Recargos", _lt("Surcharges"), "manual"),
    (65, "Interés indemnizatorio", _lt("Compensatory interest"), "manual"),
    (66, "Sanciones", _lt("Sanctions"), "manual"),
    (67, "Total a pagar", _lt("Total to pay"), "derived"),
    (68, "Total general", _lt("Grand total"), "derived"),
]
# R8: manual liquidation boxes that carry a counterpart account.
IT1_COUNTERPART = (28, 31, 32, 61)
# R8, R42: boxes with a computed default that the user may override.
IT1_OVERRIDABLE = (29,)


def section_of(sections, number):
    for first, last, code in sections:
        if first <= number <= last:
            return code
    return ""


def layout_for(kind, period):
    """R3: the layout of a return, or None before the first supported period."""
    for row_kind, layout, first, last in LAYOUTS:
        if row_kind == kind and period >= first and (last is None or period <= last):
            return layout
    return None


def ir17_box_numbers(layout):
    """{meaning: box number} of the IR-17 totals in a layout (Appendix B.2)."""
    index = 4 if layout == "2025" else 5
    return {row[0]: row[index] for row in IR17_TOTALS}


def ir17_lines(layout):
    """[(line, concept, DGII name, label, rate as Decimal percent)] of a layout."""
    index = 4 if layout == "2025" else 5
    return [
        (row[0], row[1], row[2], row[3], Decimal(row[index]))
        for row in IR17_LINES
        if row[index] is not None
    ]


def _definition(code, form, section, number, label_es, label_en, kind, **flags):
    return {
        "code": code,
        "form": form,
        "section": section,
        "number": number,
        "column": flags.get("column", False),
        "kind": kind,
        "label_es": label_es,
        "label_en": label_en,
        "has_quantity": flags.get("has_quantity", False),
        "has_second": flags.get("has_second", False),
        "has_rate": flags.get("has_rate", False),
        "edit_amount": flags.get("edit_amount", False),
        "edit_second": flags.get("edit_second", False),
        "overridable": flags.get("overridable", False),
        "has_counterpart": flags.get("has_counterpart", False),
    }


def _anexo_definitions():
    result = []
    for number, label_es, label_en, kind in ANEXO_BOXES:
        section = section_of(ANEXO_SECTIONS, number)
        flags = {
            "has_quantity": number in ANEXO_QUANTITY,
            "has_second": number in ANEXO_TWO_AMOUNTS,
        }
        if number in (35, 39, 40):
            flags.update(edit_amount=True, edit_second=True)
        elif number == 36:
            flags.update(edit_second=True)
        elif number == 34:
            # R34: a manual addition to the total invoiced.
            flags.update(edit_amount=True)
        if number < 45 or number == 54:
            result.append(
                _definition(
                    f"anexo_{number}",
                    "anexo",
                    section,
                    number,
                    label_es,
                    label_en,
                    kind,
                    **flags,
                )
            )
            continue
        for column, _label in COLUMNS:
            result.append(
                _definition(
                    f"anexo_{number}_{column}",
                    "anexo",
                    section,
                    number,
                    label_es,
                    label_en,
                    kind,
                    column=column,
                    **flags,
                )
            )
    return result


def _it1_definitions():
    result = []
    for number, label_es, label_en, kind in IT1_BOXES:
        flags = {
            "edit_amount": kind == "manual",
            "has_counterpart": number in IT1_COUNTERPART,
            "overridable": number in IT1_OVERRIDABLE,
        }
        result.append(
            _definition(
                f"it1_{number}",
                "it1",
                section_of(IT1_SECTIONS, number),
                number,
                label_es,
                label_en,
                kind,
                **flags,
            )
        )
    return result


def _ir17_definitions(layout):
    result = []
    for line, _concept, label_es, label_en, _rate in ir17_lines(layout):
        result.append(
            _definition(
                f"ir17_{line}",
                "ir17",
                "IR17-II",
                line,
                label_es,
                label_en,
                "computed",
                has_second=True,
                has_rate=True,
            )
        )
    numbers = ir17_box_numbers(layout)
    for key, label_es, label_en, kind, _b25, _b26 in IR17_TOTALS:
        flags = {
            "edit_amount": kind == "manual",
            "has_counterpart": key in ("offsets", "payments"),
            "overridable": key == "previous_credit",
        }
        if key == "complementary":
            flags.update(has_second=True, has_rate=True)
        result.append(
            _definition(
                f"ir17_{numbers[key]}",
                "ir17",
                IR17_SECTION_KEYS[key],
                numbers[key],
                label_es,
                label_en,
                kind,
                **flags,
            )
        )
    return result


def _r9c_definitions():
    result = []
    totals = {
        "es": (17, _lt("Total withheld, Spain")),
        "ca": (34, _lt("Total withheld, Canada")),
    }
    for country, offset in TREATY_COUNTRY_OFFSET.items():
        for code, label in TREATY_INCOME_TYPES:
            number = offset + int(code)
            result.append(
                _definition(
                    f"r9c_{number}",
                    "r9c",
                    "R9C-II",
                    number,
                    f"{TREATY_COUNTRY_NAMES[country]} - {code}",
                    label,
                    "computed",
                    has_second=True,
                    has_rate=True,
                )
            )
        number, label = totals[country]
        result.append(
            _definition(
                f"r9c_{number}",
                "r9c",
                "R9C-II",
                number,
                f"TOTAL {TREATY_COUNTRY_NAMES[country]}",
                label,
                "derived",
            )
        )
    result.append(
        _definition(
            "r9c_35",
            "r9c",
            "R9C-II",
            35,
            "TOTAL GENERAL",
            _lt("Total treaty withholdings"),
            "derived",
        )
    )
    return result


def box_definitions(kind, layout):
    """Every box of a layout in DGII's order (R7). Each definition is a dict with
    code, form, section, number, column, kind, label_es, label_en (lazy) and the
    flags of the values it holds."""
    if kind == "it1":
        return _anexo_definitions() + _it1_definitions()
    return _ir17_definitions(layout) + _r9c_definitions()


# Appendix C: presets by l10n_do tax template id.
TAX_PRESETS = {
    "tax_18_sale": {"l10n_do_dgii_it1_sales_class": "18"},
    "tax_0_sale": {"l10n_do_dgii_it1_sales_class": "exempt"},
    "tax_18_of_10": {"l10n_do_dgii_it1_sales_class": "construction_10"},
    "tax_18_purch_serv": {"l10n_do_dgii_it1_purchase_column": "services"},
    "tax_18_10_total_mount": {"l10n_do_dgii_it1_purchase_column": "services"},
    "tax_18_importation": {"l10n_do_dgii_it1_purchase_column": "imports"},
    "tax_18_property_cost": {
        "l10n_do_dgii_it1_purchase_column": "goods",
        "l10n_do_dgii_it1_purchase_row": "other",
    },
    "tax_18_serv_cost": {
        "l10n_do_dgii_it1_purchase_column": "services",
        "l10n_do_dgii_it1_purchase_row": "other",
    },
    "ret_100_tax_person": {"l10n_do_dgii_it1_withholding_box": "39"},
    "ret_100_tax_nonprofit": {"l10n_do_dgii_it1_withholding_box": "40"},
    "ret_100_tax_security": {"l10n_do_dgii_it1_withholding_box": "42"},
    "ret_30_tax_moral": {"l10n_do_dgii_it1_withholding_box": "43"},
    "ret_30_tax_freelance": {"l10n_do_dgii_it1_withholding_box": "43"},
    "ret_75_tax_nonformal": {"l10n_do_dgii_it1_withholding_box": "47"},
    "ret_100_tax_nonformal": {"l10n_do_dgii_it1_withholding_box": "47"},
    "ret_15_income_rent": {"l10n_do_dgii_ir17_concept": "rent"},
    "ret_15_income_person": {"l10n_do_dgii_ir17_concept": "fees"},
    "ret_2_income_transfer": {"l10n_do_dgii_ir17_concept": "property_transfer"},
    "ret_10_income_dividend": {"l10n_do_dgii_ir17_concept": "dividends"},
    "ret_27_income_remittance": {"l10n_do_dgii_ir17_concept": "remittances"},
    "ret_3_income_article_70": {"l10n_do_dgii_ir17_concept": "other_income_art70"},
    "ret_3_income_person": {"l10n_do_dgii_ir17_concept": "other_withholdings"},
    "ret_15_income_foreign_royalties_technology": {
        "l10n_do_dgii_ir17_concept": "royalties_nr"
    },
}
for _xmlid in (
    "tax_18_purch",
    "tax_16_purch",
    "tax_9_purch",
    "tax_8_purch",
    "tax_0_purch",
):
    TAX_PRESETS[_xmlid] = {"l10n_do_dgii_it1_purchase_column": "goods"}

# R62: l10n_do chart accounts used as defaults of the settings.
DEFAULT_CARRIED_FORWARD_ACCOUNT = "11080303"
DEFAULT_NON_ADMITTED_ACCOUNT = "51010500"
