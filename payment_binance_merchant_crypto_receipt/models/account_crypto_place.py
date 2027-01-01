# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Binance Pay rows for the reconciliation of a place (spec R82, R88)."""

from datetime import timedelta

from odoo import models

from odoo.addons.account_crypto_ledger.models.crypto_tools import to_decimal
from odoo.addons.payment_binance_merchant import const

from .payment_transaction import PAID_STATUSES, from_milliseconds
from .source_results import as_text, merge_source_results

# Transactions are chosen by the time Binance reports them paid (or, when it
# is not known, the time they were done) with a margin; rows outside the
# period are left out afterwards.
MARGIN = timedelta(days=1)


class AccountCryptoPlace(models.Model):
    _inherit = "account.crypto.place"

    def _crypto_source_rows(self, since, until):
        """R88: for a place that a Binance Pay provider maps, one row per
        paid Binance Pay transaction of the place in the period, from the
        order query. Refunds and balances come by file import."""
        result = super()._crypto_source_rows(since, until)
        self.ensure_one()
        links = (
            self.env["payment.provider.crypto.place"]
            .sudo()
            .search(
                [
                    ("place_id", "=", self.id),
                    ("provider_id.code", "=", const.PROVIDER_CODE),
                ],
                order="id",
            )
        )
        if not links:
            return result
        return merge_source_results(
            result, {"rows": self._crypto_binance_rows(links, since, until)}
        )

    def _crypto_binance_transactions(self, provider, codes, since, until):
        start, end = since - MARGIN, until + MARGIN
        return (
            self.env["payment.transaction"]
            .sudo()
            .search(
                [
                    ("provider_id", "=", provider.id),
                    ("operation", "not in", ("refund", "validation")),
                    ("state", "=", "done"),
                    ("provider_reference", "!=", False),
                    ("binance_order_currency", "in", sorted(codes)),
                    "|",
                    "&",
                    ("binance_transact_time", ">=", start),
                    ("binance_transact_time", "<=", end),
                    "&",
                    ("binance_transact_time", "=", False),
                    "&",
                    ("last_state_change", ">=", start),
                    ("last_state_change", "<=", end),
                ],
                order="id",
            )
        )

    def _crypto_binance_rows(self, links, since, until):
        self.ensure_one()
        rows = []
        for provider in links.provider_id:
            keys = set(
                links.filtered(lambda link, p=provider: link.provider_id == p).mapped(
                    "place_key"
                )
            )
            codes = {key.split(":")[0] for key in keys if key.endswith(":internal")}
            if not codes:
                continue
            for tx in self._crypto_binance_transactions(provider, codes, since, until):
                data = provider._crypto_binance_order(tx.provider_reference)
                code = as_text(data.get("currency"), "").upper()
                if data.get("status") not in PAID_STATUSES or code not in codes:
                    continue
                when = from_milliseconds(data.get("transactTime"))
                if not when or not since <= when <= until:
                    continue
                amount = data.get("orderAmount")
                if amount in (None, ""):
                    amount = data.get("totalFee")
                commission = as_text(data.get("commission"))
                rows.append(
                    {
                        "reference": as_text(data.get("prepayId"), "")
                        or tx.provider_reference,
                        "time": when,
                        "kind": "receipt",
                        "asset": code,
                        "quantity": format(
                            to_decimal(as_text(amount)) - to_decimal(commission), "f"
                        ),
                        "fee": commission,
                        "order_ref": as_text(data.get("merchantTradeNo"), ""),
                        "raw": data,
                    }
                )
        return rows
