"""Constants of the reading of Dominican vendor bills from PDF text (spec
specs/l10n_do_bill_pdf_text.md)."""

MIB = 1024 * 1024

# R3.4: system parameters and their defaults (Q7).
PARAMS = {
    "inline_files": ("l10n_do_bill.inline_files", 5),
    "inline_seconds": ("l10n_do_bill.inline_seconds", 30),
    "max_file_mib": ("l10n_do_bill.max_file_mib", 20),
    "max_pages": ("l10n_do_bill.max_pages", 20),
    "max_text_chars": ("l10n_do_bill.max_text_chars", 200000),
    "child_cpu_seconds": ("l10n_do_bill.child_cpu_seconds", 30),
    "child_memory_mib": ("l10n_do_bill.child_memory_mib", 1024),
    "max_image_megapixels": ("l10n_do_bill.max_image_megapixels", 40),
}
# R49, Q6: empty by default.
PARAM_NCF_CHECK_URL = "l10n_do_bill.ncf_check_url"

# R6.1: the PDF signature is looked for in the first 1,024 bytes.
PDF_MARK = b"%PDF-"
PDF_HEAD = 1024
# R68: shown file names.
MAX_NAME = 255
# R71: stored content of these states goes 90 days after the reading.
PURGE_DAYS = 90
PURGED_STATES = ("refused", "repeated", "discarded", "failed")
# R16: fewer characters than this (spaces excluded) means no text layer.
MIN_TEXT_CHARS = 20

CHANNELS = [
    ("upload", "Upload"),
    ("email", "E-mail"),
    ("chatter", "Message on the bill"),
]
KINDS = [("pdf", "PDF"), ("image", "Image")]

# R10
STATES = [
    ("queued", "Queued"),
    ("to_review", "To review"),
    ("confirmed", "Confirmed"),
    ("attached", "Attached to an existing document"),
    ("repeated", "Same file already read"),
    ("superseded", "Replaced by the e-CF XML"),
    ("nothing_read", "Nothing could be read"),
    ("refused", "Refused"),
    ("failed", "Failed"),
    ("discarded", "Discarded"),
]
# R12.1: an upload with a reading in one of these opens the list of readings.
ATTENTION_STATES = ("queued", "refused", "failed")
# Readings whose bill is a "read bill" (Terms).
READ_BILL_STATES = ("to_review", "confirmed")
# R12.2: readings that need a new bill.
NEEDS_BILL_STATES = ("to_review", "nothing_read", "failed")

# R11, R14, R15: reason codes of refused and failed readings.
REASONS = [
    ("own_document", "The company's own document"),
    ("qr_test_environment", "QR code of a test environment"),
    ("consumer_refused", "Consumer invoice refused"),
    ("duplicate_several", "Several bills already have it"),
    ("too_large", "Too large"),
    ("too_complex", "Too complex"),
    ("unreadable_file", "Unreadable file"),
]

# R17
SOURCES = [
    ("xml", "e-CF XML"),
    ("user", "Entered by a person"),
    ("qr", "QR code"),
    ("layout", "Supplier layout"),
    ("text", "PDF text"),
    ("registry", "DGII taxpayer list"),
    ("partner", "Existing contact"),
    ("computed", "Calculated"),
    ("default", "Company default"),
]
SOURCE_ORDER = [code for code, _label in SOURCES]
# R19
CONFIDENCES = [("high", "High"), ("medium", "Medium"), ("low", "Low")]
# R45
VALUE_STATES = [
    ("suggested", "Suggested"),
    # "Confirmed value", not "Confirmed": a reading's state has that label, and
    # Spanish needs "Confirmada" for a reading and "Confirmado" for a value.
    ("confirmed", "Confirmed value"),
    ("edited", "Edited"),
    ("replaced_by_xml", "Replaced by the XML"),
]
SEVERITIES = [("error", "Error"), ("warning", "Warning"), ("info", "Information")]

# R18: the closed list of values, in the order they are shown. The rate keys
# (taxable_<r>, itbis_<r>) follow the company's ITBIS rates (R43.1).
FIXED_KEYS_BEFORE = (
    "supplier_rnc",
    "supplier_name",
    "buyer_rnc",
    "fiscal_number",
    "modified_fiscal_number",
    "invoice_date",
    "ncf_expiry",
    "due_date",
    "currency",
)
FIXED_KEYS_AFTER = (
    "exempt",
    "tip",
    "other_taxes",
    "total",
    "purchase_kind",
    "security_code",
    "signature_time",
)
# Value types: how a value is checked, stored and shown.
KEY_TYPES = {
    "supplier_rnc": "rnc",
    "buyer_rnc": "rnc",
    "supplier_name": "text",
    "fiscal_number": "ncf",
    "modified_fiscal_number": "ncf",
    "invoice_date": "date",
    "ncf_expiry": "date",
    "due_date": "date",
    "currency": "currency",
    "exempt": "amount",
    "tip": "amount",
    "other_taxes": "amount",
    "total": "amount",
    "purchase_kind": "kind",
    "security_code": "code",
    "signature_time": "datetime",
}
PURCHASE_KINDS = [("goods", "Goods"), ("services", "Services")]

# R43.1: preset ITBIS rates and billing indicators.
DEFAULT_RATES = ((18, "1"), (16, "2"))
# R43.2: preset fiscal types whose sequences do not expire.
DEFAULT_NON_EXPIRING = "02,04,12,32,34"

# R26: document kinds by fiscal type.
DEBIT_TYPES = ("03", "33")
CREDIT_TYPES = ("04", "34")
CONSUMER_TYPES = ("02", "32")
BUYER_ISSUED_TYPES = ("11", "13", "17", "41", "43", "47")
# R44 buyer_missing: credit-fiscal types.
CREDIT_FISCAL_TYPES = ("01", "31")

# Section J: the legal settings of this module (S1 is the import's).
P1_VALUES = [
    ("wait_xml", "Wait for the e-CF XML before posting"),
    ("manual_check", "Post with the printed representation after a DGII check"),
]
P2_VALUES = [
    ("block", "Do not post documents issued after their expiry"),
    ("warn", "Warn and allow posting after review"),
]
P3_VALUES = [
    ("required", "Require the record of the DGII check before posting"),
    ("not_recorded", "The company checks by its own means; nothing is recorded"),
]
SETTING_FIELDS = {
    "p1_printout": "l10n_do_bill_p1_printout",
    "p2_expired": "l10n_do_bill_p2_expired",
    "p3_check_record": "l10n_do_bill_p3_check_record",
}
LOG_SETTINGS = [
    ("p1_printout", "e-CF printouts whose XML has not arrived"),
    ("p2_expired", "NCF issued after its sequence expired"),
    ("p3_check_record", "Record of the DGII validity check"),
    ("itbis_rates", "ITBIS rates"),
    ("non_expiring_types", "Fiscal types whose sequences do not expire"),
]

# R49
DGII_RESULTS = [
    ("valid", "Valid"),
    ("not_valid", "Not valid"),
    ("not_found", "Not found"),
]
MAX_NOTE = 500

# R28: date formats of layout rules (those of R22) and decimal separators.
DATE_FORMATS = [
    ("dd/mm/yyyy", "dd/mm/yyyy"),
    ("dd-mm-yyyy", "dd-mm-yyyy"),
    ("dd.mm.yyyy", "dd.mm.yyyy"),
    ("yyyy-mm-dd", "yyyy-mm-dd"),
    ("d de mes de yyyy", "d de <mes> de yyyy"),
]
DECIMAL_SEPARATORS = [(".", "."), (",", ",")]
MAX_EXPRESSION = 500

# R41: tolerances (Q7).
ITBIS_TOLERANCE = 1.00
TOTAL_TOLERANCE = 0.05
