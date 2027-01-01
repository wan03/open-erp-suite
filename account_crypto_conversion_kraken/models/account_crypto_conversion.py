# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoConversion(models.Model):
    _inherit = "account.crypto.conversion"

    kraken_sent_at = fields.Datetime(
        string="Sent to Kraken at",
        readonly=True,
        copy=False,
        help="An order Kraken does not know ten minutes after this time never "
        "reached its book.",
    )
