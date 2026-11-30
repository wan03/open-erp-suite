"""Constants of the e-CF receiver (spec specs/l10n_do_ecf_receiver.md)."""

# R10, Q3: types a supplier may deliver. 41, 43 and 47 are issued by the buyer.
RECEIVED_TYPES = ("31", "32", "33", "34", "44", "45", "46")

# R4: the accented spelling DGII's technical description also prints.
RECEPTION_PATH_ACCENTED = "/fe/recepción/api/ecf"

# Services of R23 (and "other" for unknown paths under /fe/, R26).
SERVICES = [
    ("seed", "Seed"),
    ("validate", "Seed validation"),
    ("reception", "Reception"),
    ("approval", "Commercial approval"),
    ("other", "Other path under /fe/"),
]
SERVICE_METHODS = {
    "seed": "GET",
    "validate": "POST",
    "reception": "POST",
    "approval": "POST",
}

# R23 (our design): defaults, as system parameters (per minute, per hour).
RATE_LIMIT_PARAM = "l10n_do_ecf_receiver.rate_limit_%s_%s"
RATE_LIMIT_DEFAULTS = {
    "seed": (30, 300),
    "validate": (10, 60),
    "reception": (120, 3000),
    "approval": (60, 1000),
}
GLOBAL_LIMIT_PARAM = "l10n_do_ecf_receiver.rate_limit_all_minute"
GLOBAL_LIMIT_DEFAULT = 1200
FAILURE_LIMIT_PARAM = "l10n_do_ecf_receiver.rate_limit_failures"
FAILURE_LIMIT_DEFAULT = 20
FAILURE_WINDOW_MINUTES = 10
FAILURE_BLOCK_MINUTES = 15

# R25 (our design): request body limits in bytes.
SIZE_LIMITS = {
    "seed": 1024,
    "validate": 64 * 1024,
    "reception": 10 * 1024 * 1024,
    "approval": 256 * 1024,
    "other": 1024,
}

# R26 (our wording): the only texts a non-200 answer carries.
ERROR_MESSAGES = {
    400: "Solicitud no válida.",
    401: "Autenticación requerida o token no válido.",
    404: "Recurso no encontrado.",
    405: "Método no permitido.",
    413: "El archivo excede el tamaño permitido.",
    429: "Demasiadas solicitudes. Intente más tarde.",
    503: "Servicio no disponible temporalmente.",
}

# R29 (our design).
LOG_RETENTION_DAYS = 90

RECEIPT_STATES = [
    ("received", "Received"),
    ("not_received", "Not received"),
    ("unanswered", "Unanswered"),
]
# R8, ARECF CodigoMotivoNoRecibido.
NOT_RECEIVED_CODES = [
    ("1", "1 - Specification error"),
    ("2", "2 - Digital signature error"),
    ("3", "3 - Duplicate submission"),
    ("4", "4 - Buyer RNC does not correspond"),
]

DGII_STATES = [
    ("pending", "Waiting for DGII"),
    ("accepted", "Accepted"),
    ("accepted_conditional", "Conditionally accepted"),
    ("rejected", "Rejected"),
    ("unconfirmed", "Unconfirmed"),
    ("not_checkable", "Not checkable (certification)"),
]
DGII_ACCEPTED = ("accepted", "accepted_conditional")
# R32 (our design): minutes between checks, then every 6 hours, for 10 days.
DGII_CHECK_DELAYS = (1, 5, 15, 60)
DGII_CHECK_LATER = 6 * 60
DGII_CHECK_STOP_DAYS = 10

BILL_STATES = [
    ("none", "No bill"),
    ("created", "Bill created"),
    ("failed", "Bill creation failed"),
    ("not_applicable", "No bill (not applicable)"),
]

# R60: the closed list of review reasons.
REASON_CODES = [
    ("supplier_not_found", "Supplier not found"),
    ("supplier_ambiguous", "Several suppliers have this RNC"),
    ("tax_unmapped", "Tax not mapped"),
    ("additional_tax_unsupported", "Additional tax not supported"),
    ("withholding_declared", "Withholding declared by the supplier"),
    ("non_billable_lines", "Non-billable lines"),
    ("currency_unknown", "Currency unknown or inactive"),
    ("reference_not_found", "Referenced document not found"),
    ("text_correction", "Text correction note"),
    ("special_discount", "Special discount (Norma 10-07)"),
    ("totals_mismatch", "Totals do not match"),
    ("dgii_rejected", "Rejected by DGII"),
    ("dgii_data_mismatch", "DGII data differ from the document"),
    ("dgii_unconfirmed", "DGII did not confirm the document"),
]
# R31 (our design): length of the reason for clearing a DGII data mismatch.
MISMATCH_REASON_MAX = 500
# R2, R65 (our design): the default expense type preset for received e-CF.
DEFAULT_EXPENSE_TYPE = "02"
# R48: reasons the module re-checks when the bill is saved.
RECHECKED_REASONS = (
    "supplier_not_found",
    "supplier_ambiguous",
    "tax_unmapped",
    "currency_unknown",
    "totals_mismatch",
)

GOODS_SERVICES = [("1", "Goods"), ("2", "Services"), ("any", "Any")]

APPROVAL_DECISIONS = [("approved", "Approved"), ("rejected", "Rejected")]
SUPPLIER_STATES = [
    ("to_send", "To send"),
    ("sent", "Delivered"),
    ("refused", "Refused by the supplier"),
    ("not_listed", "Supplier not listed"),
    ("failed", "Delivery failed"),
]
DGII_APPROVAL_STATES = [
    ("to_send", "To send"),
    ("registered", "Registered"),
    ("refused", "Refused by DGII"),
    ("failed", "Sending failed"),
]
# R55: retried with issuer R51's back-off, flagged for review after 72 hours.
APPROVAL_RETRY_HOURS = 72

# R37, issuer Appendix A.3.9 D17: DGII currency code -> ISO code.
DGII_TO_ISO_CURRENCY = {"CHY": "CNY", "VEF": "VES"}
