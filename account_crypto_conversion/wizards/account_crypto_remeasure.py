# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models

from odoo.addons.account_crypto_ledger.models.crypto_tools import decimal_text

from ..models.errors import CryptoConnectorError


class AccountCryptoRemeasureWizard(models.TransientModel):
    """R29: with P11 ``connector_ticker``, the closing price is the ticker
    of an exchange account that lists the coin."""

    _inherit = "account.crypto.remeasure.wizard"

    def _crypto_connector_price(self, coin, cutoff):
        accounts = (
            self.env["account.crypto.exchange.account"]
            .sudo()
            .search([("company_id", "=", self.company_id.id), ("enabled", "=", True)])
        )
        for account in accounts.filtered(lambda acc: acc._crypto_place_for(coin)):
            currencies = account.journal_ids.mapped(
                lambda journal: journal.currency_id or journal.company_id.currency_id
            )
            for currency in currencies:
                try:
                    ticker = account._crypto_ticker(coin.code, currency.name)
                except CryptoConnectorError:
                    continue
                price = ticker.get("last") or ticker.get("bid")
                if not price:
                    continue
                return (
                    self.env["account.crypto.price"]
                    .sudo()
                    .create(
                        {
                            "company_id": self.company_id.id,
                            "coin_id": coin.id,
                            "quote_currency_id": currency.id,
                            "price_text": decimal_text(price),
                            "time": fields.Datetime.now(),
                            "source": "exchange_ticker",
                            "reference": account.name,
                        }
                    )
                    .with_env(self.env)
                )
        return super()._crypto_connector_price(coin, cutoff)
