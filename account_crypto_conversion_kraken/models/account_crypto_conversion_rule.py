# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class AccountCryptoConversionRule(models.Model):
    _inherit = "account.crypto.conversion.rule"

    def _crypto_size(self, account, queue, usable):
        """R72: a coin with no online market on Kraken blocks its rule with
        "Kraken no ofrece {coin}/{target} para esta cuenta."."""
        if account.connector != "kraken":
            return super()._crypto_size(account, queue, usable)
        market = self._crypto_market(account)
        if not market or market.get("status") != "online":
            self._crypto_note(
                account._crypto_kraken_no_market(
                    self.coin_id.code, self._crypto_target_code()
                )
            )
            return None
        rule = self.with_context(crypto_kraken_market=market)
        return super(AccountCryptoConversionRule, rule)._crypto_size(
            account, queue, usable
        )

    def _crypto_market(self, account):
        market = self.env.context.get("crypto_kraken_market")
        if market and account.connector == "kraken":
            return market
        return super()._crypto_market(account)
