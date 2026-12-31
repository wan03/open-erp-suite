# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoExchangeAccount(models.Model):
    _inherit = "account.crypto.exchange.account"

    connector = fields.Selection(
        selection_add=[("kraken", "Kraken")], ondelete={"kraken": "set default"}
    )
