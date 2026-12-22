"""Constants of DGII's e-CF format v1.0 (spec specs/l10n_do_ecf.md, Appendix A)."""

import re
from datetime import timedelta, timezone

DO_TZ = timezone(timedelta(hours=-4))  # R27: Dominican time, no daylight saving

ECF_TYPES = ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47")

# R8: allowed types per move kind.
SALE_INVOICE_TYPES = ("31", "32", "44", "45", "46")
DEBIT_NOTE_TYPES = ("33",)
CREDIT_NOTE_TYPES = ("34",)
PURCHASE_TYPES = ("41", "43", "47")
NOTE_TYPES = ("33", "34")

# R120: the modification codes each note type accepts.
NOTE_CODES = {"33": ("3",), "34": ("1", "2", "3")}
# R125, R126: e-CF document states that hold no valid document for DGII.
VOID_STATES = ("rejected", "annulled")
# R123: a credit note more than this many days after the modified document
# credits only the price.
CREDIT_NOTE_ITBIS_DAYS = 30

# R14, R20: no expiry date in the XML or the printed representation.
NO_EXPIRY_TYPES = ("32", "34")

# R63, Q9: types delivered to electronic buyers.
DELIVERED_TYPES = ("31", "33", "34", "44", "45", "46")

# R58: type 32 below this total (DOP) goes to DGII as an RFCE.
RFCE_THRESHOLD = 250000.00

ENVIRONMENTS = [
    ("testecf", "Pre-certification"),
    ("certecf", "Certification"),
    ("ecf", "Production"),
]

ECF_STATES = [
    ("to_send", "To send"),
    ("sent", "Sent, waiting for DGII"),
    ("accepted", "Accepted"),
    ("accepted_conditional", "Accepted with observations"),
    ("rejected", "Rejected"),
    ("send_failed", "Sending failed"),
    ("annulled", "Voided (ANECF)"),
]
FINAL_STATES = ("accepted", "accepted_conditional", "rejected", "annulled")
ACCEPTED_STATES = ("accepted", "accepted_conditional")

DELIVERY_STATES = [
    ("pending", "Pending"),
    ("received", "Received by the buyer"),
    # R70a: a valid receipt whose signer is not trusted for the buyer.
    ("received_unverified", "Received, signer not verified"),
    ("not_received", "Not received by the buyer"),
    ("not_electronic", "Buyer is not an electronic receiver"),
    ("delivery_error", "Delivery error"),
    ("not_applicable", "Not delivered"),
]

APPROVAL_STATES = [
    ("approved", "Approved by the buyer"),
    ("refused", "Refused by the buyer"),
]

# R12: DGII's modification codes, with DGII's descriptions (printed, R80).
MODIFICATION_CODES = [
    ("1", "Anula el NCF modificado"),
    ("2", "Corrige Texto del Comprobante Fiscal modificado"),
    ("3", "Corrige montos del NCF modificado"),
    ("4", "Reemplazo NCF emitido en contingencia"),
    # R80: our wording, after DGII's code list (code 5, R126).
    ("5", "Referencia a factura de consumo electrónica"),
]
# R127: default reason of the credit note that voids a consumer invoice replaced
# by a tax-credit invoice (our wording).
TAX_CREDIT_REASON = "Sustituida por factura de crédito fiscal"
# R80: printed on a type 34 with IndicadorNotaCredito 1 (our wording).
LATE_CREDIT_NOTE_TEXT = "Nota de crédito emitida después de 30 días: no reduce el ITBIS"

# Appendix A.4, TipoIngresosValidationType.
INCOME_TYPES = [
    ("01", "01 - Operating income"),
    ("02", "02 - Financial income"),
    ("03", "03 - Extraordinary income"),
    ("04", "04 - Lease income"),
    ("05", "05 - Sale of depreciable assets"),
    ("06", "06 - Other income"),
]

# R30, Appendix A.4 IndicadorFacturacionType.
BILLING_INDICATORS = [
    ("0", "0 - Not billable"),
    ("1", "1 - ITBIS 18%"),
    ("2", "2 - ITBIS 16%"),
    ("3", "3 - ITBIS 0%"),
    ("4", "4 - Exempt"),
]
ITBIS_RATES = {"1": 18, "2": 16, "3": 0}

# R37, Appendix A.4 Tabla I. Codes 006-039 exist in DGII's list but are refused (Q7).
SUPPORTED_ADDITIONAL_TAX_CODES = ("001", "002", "003", "004", "005")
ADDITIONAL_TAX_CODES = [
    ("001", "001 - Legal tip"),
    ("002", "002 - Telecommunications development contribution (CDT)"),
    ("003", "003 - ISC on insurance services"),
    ("004", "004 - ISC on telecommunications services"),
    ("005", "005 - First vehicle registration"),
] + [
    (f"{code:03d}", f"{code:03d} - ISC on alcohol or tobacco") for code in range(6, 40)
]

# R77a, R104: whether a product's lines are global adjustments.
ADJUSTMENT_KINDS = [
    ("none", "None"),
    ("discount", "Global discount"),
    ("surcharge", "Global surcharge"),
]

WITHHOLDING_KINDS = [
    ("itbis", "ITBIS withheld"),
    ("isr", "ISR withheld"),
]

PARTNER_FISCAL_CATEGORIES = [
    ("taxpayer", "Taxpayer (RNC or cédula)"),
    ("final_consumer", "Final consumer"),
    ("government", "Government body"),
    ("special_regime", "Special tax regime"),
    ("foreign", "Foreign"),
]

# R7: default type per customer fiscal category.
CATEGORY_DEFAULT_TYPE = {
    "taxpayer": "31",
    "final_consumer": "32",
    "government": "45",
    "special_regime": "44",
}

# R34, Appendix A.4 Tabla II (TipoMonedaType) and D17: Odoo ISO code -> DGII code.
DGII_CURRENCY_CODES = {
    code: code
    for code in (
        "BRL",
        "CAD",
        "CHF",
        "XDR",
        "DKK",
        "EUR",
        "GBP",
        "JPY",
        "NOK",
        "SEK",
        "USD",
        "HTG",
        "MXN",
        "COP",
        "SCP",
        "VEF",
    )
}
DGII_CURRENCY_CODES.update({"CNY": "CHY", "VES": "VEF"})

# R16, D23.
ENCF_RE = re.compile(r"^E(31|32|33|34|41|43|44|45|46|47)\d{10}$")
# R11: e-NCF (13), series B (11), series A/P (19).
MODIFIED_NCF_RE = re.compile(r"^(E\d{12}|B\d{10}|[AP][0-9A-Z]{18})$")

MAX_SEQUENCE = 9999999999
MAX_LINES = 1000

# R45-R64, Integrations table.
DGII_ECF_HOST = "https://ecf.dgii.gov.do"
DGII_FC_HOST = "https://fc.dgii.gov.do"

# R68: inbound services of the issuer.
INBOUND_PATH_SEED = "/fe/autenticacion/api/semilla"
INBOUND_PATH_VALIDATE = "/fe/autenticacion/api/validacioncertificado"
INBOUND_PATH_APPROVAL = "/fe/aprobacioncomercial/api/ecf"
INBOUND_PATH_RECEPTION = "/fe/recepcion/api/ecf"
# R70 (our design): an inbound seed may be validated for 5 minutes.
INBOUND_SEED_MINUTES = 5
# Issue #11: inbound uploads larger than this are refused before parsing.
MAX_INBOUND_BYTES = 1024 * 1024

# Root element -> XSD file name (Appendix A, shipped data).
XSD_FILES = {
    "31": "e-CF 31 v.1.0.xsd",
    "32": "e-CF 32 v.1.0.xsd",
    "33": "e-CF 33 v.1.0.xsd",
    "34": "e-CF 34 v.1.0.xsd",
    "41": "e-CF 41 v.1.0.xsd",
    "43": "e-CF 43 v.1.0.xsd",
    "44": "e-CF 44 v.1.0.xsd",
    "45": "e-CF 45 v.1.0.xsd",
    "46": "e-CF 46 v.1.0.xsd",
    "47": "e-CF 47 v.1.0.xsd",
    "RFCE": "RFCE 32 v.1.0.xsd",
    "ACECF": "ACECF v.1.0.xsd",
    "ARECF": "ARECF v1.0.xsd",
    "ANECF": "ANECF v.1.0.xsd",
    "SEMILLA": "Semilla v.1.0.xsd",
}

# R82: printed type names (DGII's names).
TYPE_PRINT_NAMES = {
    "31": "Factura de Crédito Fiscal Electrónica",
    "32": "Factura de Consumo Electrónica",
    "33": "Nota de Débito Electrónica",
    "34": "Nota de Crédito Electrónica",
    "41": "Comprobante Electrónico de Compras",
    "43": "Comprobante Electrónico para Gastos Menores",
    "44": "Comprobante Electrónico para Regímenes Especiales",
    "45": "Comprobante Electrónico Gubernamental",
    "46": "Comprobante Electrónico para Exportaciones",
    "47": "Comprobante Electrónico para Pagos al Exterior",
}

# R85: DGII's prescribed contingency legend.
CONTINGENCY_LEGEND = (
    "e-CF emitido en modalidad de Contingencia, el cual podrá ser consultado para "
    "su validez fiscal, a partir de las setenta y dos (72) horas."
)

# R51: progressive back-off in minutes, then hourly, up to 72 hours.
STATUS_BACKOFF_MINUTES = (1, 2, 4, 8, 16, 32)
STATUS_STOP_HOURS = 72

# R139: the down-payment settings of a company (section D4), with their values.
DEDUCTION_MODES = [("discount", "Discount entry"), ("advance", "Advance payment")]
DEPOSIT_TYPE_CHECKS = [("none", "No check"), ("warn", "Warn"), ("refuse", "Refuse")]
DEPOSIT_LINE_KINDS = [("goods", "Goods"), ("order", "Follow the order")]
DEDUCTION_WITHHOLDINGS = [
    ("refuse", "Refuse"),
    ("spread", "Spread over the items"),
]
DOWN_PAYMENT_SETTINGS = (
    "l10n_do_ecf_deduction_mode",
    "l10n_do_ecf_deposit_type_check",
    "l10n_do_ecf_deposit_line_kind",
    "l10n_do_ecf_deduction_withholding",
)
