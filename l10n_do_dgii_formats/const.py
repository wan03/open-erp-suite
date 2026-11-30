"""Code lists and patterns of DGII's data-sending formats 606, 607, 608 and 609.

Spec: specs/l10n_do_dgii_formats.md, Appendices A-D. Labels are our own words.
"""

import re

FORMATS = [
    ("606", "606 - Purchases"),
    ("607", "607 - Sales"),
    ("608", "608 - Voided fiscal numbers"),
    ("609", "609 - Payments abroad"),
]

# R56, Q9: maximum number of detail rows per file.
ROW_LIMITS = {"606": 10000, "607": 65000, "608": 5000, "609": 10000}

# R75
FILE_NAMES = {
    "606": "DGII_F_606_{rnc}_{period}.TXT",
    "607": "DGII_F_607_{rnc}_{period}.txt",
    "608": "DGII_F_608_{rnc}_{period}.txt",
    "609": "DGII_F_609_{rnc}_{period}.txt",
}

# R89, Norma 10-2018
DEFAULT_CONSUMER_THRESHOLD = 250000.00

# Appendix B.1 (pre-electronic and legacy types) and l10n_do_ecf Appendix A.4.
B_TYPES = ("01", "02", "03", "04", "11", "12", "13", "14", "15", "16", "17")
E_TYPES = ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47")

# Appendix B.3
FIELD_RE = re.compile(r"^(?:[APQ]\d{18}|B\d{10}|E\d{12})$")
FORMAT_RE = {
    "606": re.compile(
        r"^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-5]|17)\d{8}"
        r"|E(?:3[1-4]|4[1345]|47)\d{10})$"
    ),
    "607": re.compile(
        r"^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-6])\d{8})$"
    ),
    # TODO: question 1 on the issue. R83 says 11 or 19 characters; Appendix B.3
    # prints [AP]\d{17} (18), which no number accepted by R15 can match.
    "608": re.compile(r"^(?:[AP]\d{18}|B\d{10})$"),
}
# Pattern of a modified NCF: any number the field pattern accepts.
MODIFIED_RE = FIELD_RE

# R19
NOTE_TYPES_B = ("03", "04")
NOTE_TYPES_E = ("33", "34")
CREDIT_NOTE_TYPES = ("04", "34")

# R12, R40, R84 (Appendix B.1: 41 = 11, 43 = 13, 47 = 17).
OWN_ID_TYPES_606 = ("13", "17", "43", "47")
ABROAD_TYPES = ("17", "47")
NON_REGISTERED_TYPES = ("11", "41")

# Appendix B.4
EXPENSE_TYPES = [
    ("01", "01 - Personnel expenses"),
    ("02", "02 - Work, supplies and services"),
    ("03", "03 - Leases"),
    ("04", "04 - Fixed-asset expenses"),
    ("05", "05 - Representation expenses"),
    ("06", "06 - Other allowed deductions"),
    ("07", "07 - Financial expenses"),
    ("08", "08 - Extraordinary expenses"),
    ("09", "09 - Purchases and costs of goods sold"),
    ("10", "10 - Asset acquisitions"),
    ("11", "11 - Insurance expenses"),
]

# Appendix B.6
ISR_TYPES = [
    ("01", "01 - Rent"),
    ("02", "02 - Fees for services"),
    ("03", "03 - Other income"),
    ("04", "04 - Other income (presumed)"),
    ("05", "05 - Interest paid to resident companies"),
    ("06", "06 - Interest paid to resident individuals"),
    ("07", "07 - Withholding by suppliers of the State"),
    ("08", "08 - Telephone games"),
    ("09", "09 - Beef-cattle subsector"),
]
# R96 (from DGII's pre-validator): ISR limit of each ISR withholding type, by the
# period of the report. Each type gives the 606 field the rate applies to, and
# (first period, percent) pairs, oldest first: a rate applies from its period until
# the next pair's. A later change of rates adds a pair. Periods before 201805 (the
# Norma 07-2018 format) take the first pair.
ISR_MAX_RATES = {
    "01": ("f606_08", (("201805", 10.0), ("202607", 15.0))),
    "02": ("f606_08", (("201805", 10.0), ("202607", 15.0))),
    "03": ("f606_08", (("201805", 10.0), ("202607", 15.0))),
    # Q16: 3 % from 202607, the rate DGII states (confirmed by the maintainer).
    "04": ("f606_08", (("201805", 2.0), ("202607", 3.0))),
    "05": ("f606_08", (("201805", 1.0),)),
    "06": ("f606_08", (("201805", 10.0),)),
    "07": ("f606_10", (("201805", 5.0),)),
    "08": ("f606_08", (("201805", 5.0),)),
    "09": ("f606_09", (("201805", 1.0),)),
}
# R99: the ISR type of the beef-cattle subsector and the NCF it needs (B11 or E41;
# Q22: legacy 19-character numbers are refused).
ISR_CATTLE_TYPE = "09"
ISR_CATTLE_EXPENSE_TYPE = "02"
ISR_CATTLE_NCF = (("B11", 11), ("E41", 13))
# R101: from this period a governmental e-CF paid without ISR is written with ISR
# type 07 and no amount.
GOVERNMENT_ECF_PREFIX = "E45"
GOVERNMENT_ECF_ISR_TYPE = "07"
GOVERNMENT_ECF_FROM = "202607"

# Appendix B.7
PAYMENT_CODES = [
    ("01", "01 - Cash"),
    ("02", "02 - Cheque, transfer or deposit"),
    ("03", "03 - Credit or debit card"),
    ("04", "04 - Purchase on credit"),
    ("05", "05 - Barter"),
    ("06", "06 - Credit notes"),
    ("07", "07 - Mixed"),
]

# R41
JOURNAL_METHODS = [
    ("cash", "Cash"),
    ("bank", "Cheque, transfer or deposit"),
    ("card", "Card"),
    ("barter", "Barter"),
    ("other", "Other"),
]
JOURNAL_METHOD_DEFAULTS = {"cash": "cash", "bank": "bank", "credit": "card"}
# R42
JOURNAL_METHOD_606 = {
    "cash": "01",
    "bank": "02",
    "card": "03",
    "barter": "05",
    "other": "02",
}

# Appendix B.8
VOID_REASONS = [
    ("01", "01 - Damaged pre-printed invoice"),
    ("02", "02 - Printing errors (pre-printed invoice)"),
    ("03", "03 - Defective printing"),
    ("04", "04 - Correction of information"),
    ("05", "05 - Change of products"),
    ("06", "06 - Return of products"),
    ("07", "07 - Omission of products"),
    ("08", "08 - NCF sequence errors"),
    ("09", "09 - Cessation of operations"),
    ("10", "10 - Loss or theft of invoice books"),
]

# Appendix B.9
SERVICE_TYPES = [
    ("1", "1 - Personnel expenses"),
    ("2", "2 - Work, supplies and services"),
    ("3", "3 - Leases"),
    ("4", "4 - Fixed-asset expenses"),
    ("5", "5 - Representation expenses"),
    ("6", "6 - Financial expenses"),
    ("7", "7 - Insurance expenses"),
    ("8", "8 - Royalties and other intangibles"),
]
SERVICE_DETAILS = [
    ("11", "11 - Salaries and wages"),
    ("12", "12 - Other personnel expenses"),
    ("21", "21 - Professional fees (companies)"),
    ("22", "22 - Professional fees (individuals)"),
    ("23", "23 - Security, courier, transport and other services (individuals)"),
    ("24", "24 - Security, courier, transport and other services (companies)"),
    ("31", "31 - Real estate leases (individuals)"),
    ("32", "32 - Real estate leases (companies)"),
    ("33", "33 - Other leases"),
    ("41", "41 - Repair"),
    ("42", "42 - Maintenance"),
    ("51", "51 - Public relations"),
    ("52", "52 - Advertising"),
    ("53", "53 - Promotions"),
    ("54", "54 - Other representation expenses"),
    ("61", "61 - Loans from banks"),
    ("62", "62 - Loans from finance companies"),
    ("63", "63 - Loans from individuals"),
    ("64", "64 - Loans from international bodies"),
    ("65", "65 - Other financial expenses"),
    ("71", "71 - Insurance"),
    ("81", "81 - Assignment or use of trademarks"),
    ("82", "82 - Know-how transfer"),
    ("83", "83 - Assignment or use of patents"),
    ("84", "84 - Other royalties"),
]

# R28
TAX_CATEGORIES = [
    ("itbis", "ITBIS"),
    ("itbis_withholding", "ITBIS withheld"),
    ("isr_withholding", "ISR withheld"),
    ("isc", "Selective consumption tax (ISC)"),
    ("legal_tip", "Legal tip"),
    ("other", "Other taxes and fees"),
]
WITHHOLDING_CATEGORIES = ("itbis_withholding", "isr_withholding")

# R30
ITBIS_TREATMENTS = [
    ("deductible", "Deductible"),
    ("cost", "Carried to cost"),
    ("proportional", "Subject to proportionality"),
]

ROW_KINDS = [
    ("first", "First report"),
    ("withholding", "Withholding row"),
    ("manual", "Manual entry"),
]
SEVERITIES = [("none", "None"), ("warning", "Warning"), ("error", "Error")]

# Appendix C, by l10n_do tax template id.
TAX_PRESETS = {}
for _xmlid in (
    "tax_0_sale",
    "tax_0_purch",
    "tax_18_sale",
    "tax_18_purch",
    "tax_16_purch",
    "tax_9_purch",
    "tax_8_purch",
    "tax_18_purch_serv",
    "tax_18_importation",
    "tax_18_of_10",
    "tax_18_10_total_mount",
):
    TAX_PRESETS[_xmlid] = {
        "l10n_do_dgii_category": "itbis",
        "l10n_do_dgii_itbis_treatment": "deductible",
    }
for _xmlid in ("tax_18_property_cost", "tax_18_serv_cost"):
    TAX_PRESETS[_xmlid] = {
        "l10n_do_dgii_category": "itbis",
        "l10n_do_dgii_itbis_treatment": "cost",
    }
for _xmlid in ("tax_tip_sale", "tax_tip_purch"):
    TAX_PRESETS[_xmlid] = {"l10n_do_dgii_category": "legal_tip"}
TAX_PRESETS["tax_10_telco"] = {"l10n_do_dgii_category": "isc"}
for _xmlid in ("tax_2_telco", "tax_0015_bank"):
    TAX_PRESETS[_xmlid] = {"l10n_do_dgii_category": "other"}
for _xmlid in (
    "ret_100_tax_security",
    "ret_100_tax_nonprofit",
    "ret_100_tax_person",
    "ret_30_tax_moral",
    "ret_30_tax_freelance",
    "ret_75_tax_nonformal",
    "ret_100_tax_nonformal",
):
    TAX_PRESETS[_xmlid] = {"l10n_do_dgii_category": "itbis_withholding"}
TAX_PRESETS["ret_15_income_rent"] = {
    "l10n_do_dgii_category": "isr_withholding",
    "l10n_do_dgii_isr_type": "01",
}
TAX_PRESETS["ret_15_income_person"] = {
    "l10n_do_dgii_category": "isr_withholding",
    "l10n_do_dgii_isr_type": "02",
}
# Q11: no ISR type until a tax adviser maps them.
for _xmlid in (
    "ret_10_income_dividend",
    "ret_3_income_person",
    "ret_2_income_transfer",
    "ret_3_income_article_70",
    "ret_27_income_remittance",
    "ret_15_income_foreign_royalties_technology",
    "ret_5_income_gov",
):
    TAX_PRESETS[_xmlid] = {"l10n_do_dgii_category": "isr_withholding"}

# Appendix D: DGII's 609 country list and the overrides to Babel's aliases.
DGII_COUNTRY_CODES = frozenset(
    """
004 008 010 012 016 020 024 028 031 032 036 040 044 048 050 051 052 056 060 064 068 070
072 074 076 084 086 090 092 096 100 104 108 112 116 120 124 132 136 140 144 148 152 156
158 162 166 170 174 175 178 180 184 188 191 192 196 203 204 208 212 218 222 226 231 232
233 234 238 239 242 246 248 250 254 258 260 262 266 268 270 275 276 288 292 296 300 304
308 312 316 320 324 328 332 334 336 340 344 348 352 356 360 364 368 372 376 380 384 388
392 398 400 404 408 410 414 417 418 422 426 428 430 434 438 440 442 446 450 454 458 462
466 470 474 478 480 484 492 496 498 499 500 504 508 512 516 520 524 528 530 533 534 540
548 554 558 562 566 570 574 578 580 581 583 584 585 586 591 598 600 604 608 612 616 620
624 626 630 634 638 642 643 646 652 654 659 660 662 666 670 674 678 682 686 688 690 694
702 703 704 705 706 710 716 724 732 736 740 744 748 752 756 760 762 764 768 772 776 780
784 788 792 795 796 798 800 804 807 818 826 831 832 833 834 840 850 854 858 860 862 876
882 887 894
""".split()
)
COUNTRY_OVERRIDES = {
    "DE": "276",
    "ET": "231",
    "FR": "250",
    "SD": "736",
    "YE": "887",
    "BQ": "530",
    "CW": "530",
}

# Appendix A: the fields of each format, in file order. Each entry is
# (field name on l10n_do_dgii.report.line, DGII's name, English description).
FORMAT_FIELDS = {
    "606": [
        ("f606_01", "RNC o Cédula", "Supplier's RNC or cédula"),
        ("f606_02", "Tipo Id", "Identification type: 1 RNC, 2 cédula"),
        ("f606_03", "Tipo Bienes y Servicios Comprados", "Expense type"),
        ("f606_04", "NCF", "Fiscal number"),
        ("f606_05", "NCF o Documento Modificado", "Modified fiscal number"),
        ("f606_06", "Fecha Comprobante", "Document date"),
        ("f606_07", "Fecha Pago", "Payment date"),
        ("f606_08", "Monto Facturado en Servicios", "Invoiced amount, services"),
        ("f606_09", "Monto Facturado en Bienes", "Invoiced amount, goods"),
        ("f606_10", "Total Monto Facturado", "Total invoiced amount"),
        ("f606_11", "ITBIS Facturado", "ITBIS invoiced"),
        ("f606_12", "ITBIS Retenido", "ITBIS withheld"),
        (
            "f606_13",
            "ITBIS sujeto a Proporcionalidad (Art. 349)",
            "ITBIS subject to proportionality",
        ),
        ("f606_14", "ITBIS llevado al Costo", "ITBIS carried to cost"),
        ("f606_15", "ITBIS por Adelantar", "ITBIS to credit"),
        ("f606_16", "ITBIS percibido en compras", "ITBIS perceived (always empty)"),
        ("f606_17", "Tipo de Retención en ISR", "ISR withholding type"),
        ("f606_18", "Monto Retención Renta", "ISR withheld"),
        ("f606_19", "ISR Percibido en compras", "ISR perceived (always empty)"),
        ("f606_20", "Impuesto Selectivo al Consumo", "Selective consumption tax"),
        ("f606_21", "Otros Impuestos/Tasas", "Other taxes and fees"),
        ("f606_22", "Monto Propina Legal", "Legal tip"),
        ("f606_23", "Forma de Pago", "Payment method"),
    ],
    "607": [
        ("f607_01", "RNC, Cédula o Pasaporte", "Customer's identification"),
        (
            "f607_02",
            "Tipo Identificación",
            "Identification type: 1 RNC, 2 cédula, 3 foreign",
        ),
        ("f607_03", "Número Comprobante Fiscal", "Fiscal number"),
        ("f607_04", "Número Comprobante Fiscal Modificado", "Modified fiscal number"),
        ("f607_05", "Tipo de Ingreso", "Income type"),
        ("f607_06", "Fecha Comprobante", "Document date"),
        ("f607_07", "Fecha de Retención", "Withholding date"),
        ("f607_08", "Monto Facturado", "Invoiced amount"),
        ("f607_09", "ITBIS Facturado", "ITBIS invoiced"),
        ("f607_10", "ITBIS Retenido por Terceros", "ITBIS withheld by the customer"),
        ("f607_11", "ITBIS Percibido", "ITBIS perceived (always empty)"),
        ("f607_12", "Retención Renta por Terceros", "ISR withheld by the customer"),
        ("f607_13", "ISR Percibido", "ISR perceived (always empty)"),
        ("f607_14", "Impuesto Selectivo al Consumo", "Selective consumption tax"),
        ("f607_15", "Otros Impuestos/Tasas", "Other taxes and fees"),
        ("f607_16", "Monto Propina Legal", "Legal tip"),
        ("f607_17", "Efectivo", "Paid in cash"),
        ("f607_18", "Cheque/Transferencia/Depósito", "Paid by cheque, transfer"),
        ("f607_19", "Tarjeta Débito/Crédito", "Paid by card"),
        ("f607_20", "Venta a Crédito", "Sale on credit"),
        ("f607_21", "Bonos o Certificados de Regalo", "Gift certificates"),
        ("f607_22", "Permuta", "Barter"),
        ("f607_23", "Otras Formas de Ventas", "Other forms of sale"),
    ],
    "608": [
        ("f608_01", "Número Comprobante Fiscal", "Voided fiscal number"),
        ("f608_02", "Fecha Comprobante", "Void date"),
        ("f608_03", "Tipo Anulación", "Void reason"),
    ],
    "609": [
        ("f609_01", "Razón Social", "Supplier name"),
        ("f609_02", "Tipo Id Tributaria", "Tax ID type: 1 individual, 2 company"),
        ("f609_03", "Id Tributaria", "Tax ID"),
        ("f609_04", "País Destino", "Destination country (ISO 3166-1 numeric)"),
        ("f609_05", "Tipo Servicio Adquirido", "Service type"),
        ("f609_06", "Detalle del Servicio Adquirido", "Service detail"),
        ("f609_07", "Parte Relacionada", "Related party: 0 no, 1 yes"),
        ("f609_08", "Número de Documento", "Document number"),
        ("f609_09", "Fecha Documento", "Document date"),
        ("f609_10", "Monto Facturado", "Invoiced amount"),
        ("f609_11", "Fecha Retención ISR", "ISR withholding date"),
        ("f609_12", "Renta Presunta", "Presumed income"),
        ("f609_13", "ISR Retenido", "ISR withheld"),
    ],
}


def normalize_ncf(value):
    """R15: strip, drop spaces and dashes, upper case."""
    if not value:
        return value
    return re.sub(r"[\s\-]", "", value).upper()


def ncf_type(ncf):
    """Terms: characters 2-3 of an 11/13-character NCF, 10-11 of a 19-character."""
    if not ncf:
        return ""
    if len(ncf) == 19:
        return ncf[9:11]
    return ncf[1:3]


def is_electronic(ncf):
    return bool(ncf) and ncf[0] == "E"


def field_shape_ok(ncf):
    """R15, Appendix B.3 union pattern with the type in B.1 or e-CF types."""
    if not ncf or not FIELD_RE.match(ncf):
        return False
    return ncf_type(ncf) in (E_TYPES if is_electronic(ncf) else B_TYPES)


def is_note_type(ncf):
    kind = ncf_type(ncf)
    return kind in (NOTE_TYPES_E if is_electronic(ncf) else NOTE_TYPES_B)


# Amount fields of each format: file field -> monetary field of the row (R48).
AMOUNT_COLUMNS = {
    "606": {
        "f606_08": "amount_services",
        "f606_09": "amount_goods",
        "f606_10": "amount_invoiced",
        "f606_11": "amount_itbis",
        "f606_12": "amount_itbis_withheld",
        "f606_13": "amount_itbis_proportional",
        "f606_14": "amount_itbis_cost",
        "f606_15": "amount_itbis_advance",
        "f606_18": "amount_isr_withheld",
        "f606_20": "amount_isc",
        "f606_21": "amount_other",
        "f606_22": "amount_tip",
    },
    "607": {
        "f607_08": "amount_invoiced",
        "f607_09": "amount_itbis",
        "f607_10": "amount_itbis_withheld",
        "f607_12": "amount_isr_withheld",
        "f607_14": "amount_isc",
        "f607_15": "amount_other",
        "f607_16": "amount_tip",
        "f607_17": "pay_cash",
        "f607_18": "pay_bank",
        "f607_19": "pay_card",
        "f607_20": "pay_credit",
        "f607_21": "pay_gift",
        "f607_22": "pay_barter",
        "f607_23": "pay_other",
    },
    "608": {},
    "609": {
        "f609_10": "amount_invoiced",
        "f609_12": "amount_presumed",
        "f609_13": "amount_isr_withheld",
    },
}
# Ledger comparison categories (R48).
LEDGER_CATEGORIES = [code for code, _label in TAX_CATEGORIES]
