# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

MODULE = "l10n_do_bank_payment_file"

# R10: how a bank is recognised as Banesco Banco Múltiple (Dominican Republic).
BANESCO_ROUTING = "111023280"
BANESCO_BIC_PREFIX = "BANSDOSD"

# R16, R17: the payment methods of this module, one per bank file format.
BANESCO_METHOD_CODE = "l10n_do_banesco"
FILE_METHOD_CODES = (BANESCO_METHOD_CODE,)

# R19, R20: the interbank channel of payments to other banks.
CHANNELS = [
    ("ach", "ACH"),
    ("lbtr", "Instant payment (LBTR)"),
]
