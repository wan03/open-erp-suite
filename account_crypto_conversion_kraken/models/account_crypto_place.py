# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoPlace(models.Model):
    _inherit = "account.crypto.place"

    kraken_asset = fields.Char(
        string="Kraken asset",
        readonly=True,
        copy=False,
        help="Kraken's asset id for this place's crypto asset, as the connector "
        "resolved it.",
    )

    def _crypto_source_rows(self, since, until):
        """R82: an exchange place of a Kraken account reports the account's
        ledger rows of its crypto asset and of money."""
        self.ensure_one()
        account = self.exchange_account_id
        if account.connector != "kraken":
            return super()._crypto_source_rows(since, until)
        rows = account.sudo()._crypto_movements(since, until)
        assets = {row["asset"] for row in rows} - {self.coin_id.code}
        others = set(
            self.env["account.crypto.coin"]
            .with_context(active_test=False)
            .search([("code", "in", list(assets))])
            .mapped("code")
        )
        return [row for row in rows if row["asset"] not in others]
