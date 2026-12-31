"""Constants of the import of suppliers' e-CF files (spec
specs/l10n_do_ecf_receiver_import.md)."""

MIB = 1024 * 1024

# R41, receiver R25: an XML file over 10 MiB is refused before parsing.
MAX_XML_BYTES = 10 * MIB
# R41: lines one entry gives after unpacking.
MAX_LINES = 500
# R42 (our design): ZIP archives.
MAX_ZIP_BYTES = 25 * MIB
MAX_ZIP_MEMBERS = 500
MAX_ZIP_TOTAL = 100 * MIB
# R42.6: shown member names.
MAX_NAME = 255
# R3, R43 (our design): files per day from e-mails, per company.
DAILY_LIMIT_DEFAULT = 2000
# R3, R30 (our design): system parameters of the inline limits.
PARAM_INLINE_FILES = "l10n_do_ecf_receiver_import.inline_files"
PARAM_INLINE_SECONDS = "l10n_do_ecf_receiver_import.inline_seconds"
INLINE_FILES_DEFAULT = 10
INLINE_SECONDS_DEFAULT = 60
# R30: each HTTP call to DGII during an import.
DGII_TIMEOUT = 10
# R51 (our design): stored content of refused, ignored and passed-on lines.
PURGE_DAYS = 90

ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06")
PDF_SIGNATURE = b"%PDF"
# R9.2: DGII documents that are not invoices.
DGII_OTHER_ROOTS = ("ARECF", "ACECF", "RFCE", "ANECF", "SemillaModel")

CHANNELS = [
    ("service", "Reception service"),
    ("upload", "Upload"),
    ("email", "E-mail"),
    ("chatter", "Chatter"),
]
BATCH_CHANNELS = [("upload", "Upload"), ("email", "E-mail")]

LINE_KINDS = [
    ("ecf", "e-CF"),
    ("pdf", "PDF"),
    ("dgii_other", "Other DGII document"),
    ("other_xml", "Other XML"),
    ("other", "Other file"),
]

LINE_STATES = [
    ("queued", "Queued"),
    ("waiting_setting", "Waiting for a setting"),
    ("imported", "Imported"),
    ("already_received", "Already received"),
    ("repeated", "Repeated"),
    ("refused", "Refused"),
    ("passed_on", "Sent to the standard import"),
    ("ignored", "Ignored (neither XML nor PDF)"),
    ("failed", "The bill could not be created"),
]
# R13: states after which an upload opens its batch.
ATTENTION_STATES = ("refused", "failed", "queued", "waiting_setting")
# R51: states whose stored file is removed after 90 days.
PURGED_STATES = ("refused", "ignored", "passed_on")

# The closed list of reason codes (texts table). Their messages are in
# tools/texts.py, rendered in the reader's language.
REASON_CODES = [
    ("too_large", "Too large"),
    ("unsafe_xml", "Unsafe XML"),
    ("unreadable", "Unreadable"),
    ("dgii_other_document", "DGII document, not an invoice"),
    ("own_document", "The company's own document"),
    ("type_not_received", "Type not received"),
    ("buyer_missing", "Buyer missing"),
    ("buyer_other_company", "Buyer is another company"),
    ("buyer_unknown", "Buyer unknown"),
    ("repeated", "Repeated in this import"),
    ("already_received", "Already received"),
    ("waiting_receipt", "Waiting for its receipt"),
    ("refused_before", "Refused before"),
    ("duplicate_other_file", "Another file with this e-NCF"),
    ("duplicate_manual_bill", "Bill entered by hand"),
    ("specification", "Specification"),
    ("signature", "Signature"),
    ("dgii_rejected", "Rejected by DGII"),
    ("type32_refused", "Consumer invoices not imported"),
    ("zip_invalid", "Invalid ZIP"),
    ("zip_nested", "ZIP inside a ZIP"),
    ("zip_encrypted", "Encrypted ZIP member"),
    ("zip_too_many", "Too many ZIP members"),
    ("zip_too_large", "ZIP content too large"),
    ("batch_limit", "Import limit"),
    ("daily_limit", "Daily e-mail limit"),
    ("waiting_setting", "Waiting for a setting"),
    ("failed", "Bill not created"),
]

# R36-R39: the legal settings, their values and the company fields keeping them.
SETTINGS = ("type32", "currency_rate", "dgii_rejected")
TYPE32_VALUES = [
    ("credit", "Record the ITBIS as tax credit"),
    ("cost", "Carry the ITBIS to cost"),
    ("refuse", "Do not import consumer invoices"),
]
CURRENCY_RATE_VALUES = [
    ("document", "Use the document's rate (TipoCambio)"),
    ("company", "Use the company's rate for the document date"),
]
DGII_REJECTED_VALUES = [
    ("no_bill", "Do not create the bill"),
    ("flag", "Create the bill flagged for review"),
]
SETTING_FIELDS = {
    "type32": "l10n_do_ecf_imp_type32",
    "currency_rate": "l10n_do_ecf_imp_currency_rate",
    "dgii_rejected": "l10n_do_ecf_imp_dgii_rejected",
}
SETTING_NAMES = [
    ("type32", "Consumer invoices (type 32) from suppliers"),
    ("currency_rate", "Exchange rate of e-CF in another currency"),
    ("dgii_rejected", "e-CF rejected by DGII"),
]

# R37: the l10n_do purchase taxes that carry ITBIS to cost (indicator 1).
COST_TAX_GOODS = "tax_18_property_cost"
COST_TAX_SERVICES = "tax_18_serv_cost"
# R29: notes on a consumer invoice follow S1 (E32... or series-B B02...).
CONSUMER_PREFIXES = ("E32", "B02")
