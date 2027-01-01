# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""BTCPay rows for the reconciliation of a place (spec R82, R84, R87)."""

from datetime import timedelta

from odoo import models

from .source_results import (
    as_text,
    from_unix_seconds,
    merge_source_results,
    unix_seconds,
)

# Invoices are filtered by their creation time: an invoice created shortly
# before the period and paid in it is still read (our design; BTCPay watches
# an invoice for late payments for up to a few days).
INVOICE_LOOKBACK = timedelta(days=7)
INVOICE_KEYS = ("id", "currency", "amount", "status", "createdTime")


class AccountCryptoPlace(models.Model):
    _inherit = "account.crypto.place"

    def _crypto_source_rows(self, since, until):
        """R87: for a place that a BTCPay provider maps, one row per settled
        payment of the place in the period; for a place that receives BTC
        on-chain, also the confirmed wallet transactions and the wallet's
        confirmed balance. Other sources are kept as they are."""
        result = super()._crypto_source_rows(since, until)
        self.ensure_one()
        links = (
            self.env["payment.provider.crypto.place"]
            .sudo()
            .search(
                [
                    ("place_id", "=", self.id),
                    ("provider_id.code", "=", "btcpayserver"),
                ],
                order="id",
            )
        )
        if not links:
            return result
        return merge_source_results(
            result, self._crypto_btcpay_rows(links, since, until)
        )

    def _crypto_btcpay_rows(self, links, since, until):
        self.ensure_one()
        Tx = self.env["payment.transaction"]
        rows = []
        balances = []
        stores = set()
        for provider in links.provider_id:
            store = (
                (provider.btcpay_location or "").rstrip("/").lower(),
                provider.btcpay_store_id,
            )
            if store in stores:
                continue
            stores.add(store)
            keys = set(
                links.filtered(lambda link, p=provider: link.provider_id == p).mapped(
                    "place_key"
                )
            )
            invoices = provider._crypto_btcpay_invoices(
                unix_seconds(since - INVOICE_LOOKBACK), unix_seconds(until)
            )
            for invoice in invoices:
                invoice_id = as_text(invoice.get("id"), "")
                if not invoice_id:
                    continue
                methods = provider._crypto_btcpay_payment_methods(invoice_id)
                for method, payment, coin, network, __ in Tx._crypto_btcpay_payments(
                    methods, strict=False, settled_only=True
                ):
                    if f"{coin}:{network}" not in keys:
                        continue
                    received = payment.get("receivedDate")
                    when = from_unix_seconds(received)
                    if not when or not since <= when <= until:
                        continue
                    rows.append(
                        {
                            "reference": as_text(payment.get("id"), ""),
                            "time": received,
                            "kind": "receipt",
                            "asset": coin,
                            "quantity": as_text(payment.get("value"), ""),
                            "fee": "0",
                            "order_ref": invoice_id,
                            "raw": {
                                "invoice": {
                                    key: invoice.get(key) for key in INVOICE_KEYS
                                },
                                "paymentMethodId": method.get("paymentMethodId"),
                                "rate": method.get("rate"),
                                "payment": payment,
                            },
                        }
                    )
            if self.coin_id.code == "BTC" and "BTC:bitcoin" in keys:
                rows += self._crypto_btcpay_wallet_rows(provider, since, until)
                balance = provider._crypto_btcpay_wallet_balance()
                if balance not in (None, False, ""):
                    balances.append(as_text(balance))
        result = {"rows": rows, "balance": None, "money_balances": {}}
        for balance in balances:
            result = merge_source_results(
                result, {"rows": [], "balance": balance, "money_balances": {}}
            )
        return result

    def _crypto_btcpay_wallet_rows(self, provider, since, until):
        """R87: the confirmed transactions of the store's on-chain wallet in
        the period, signed (coins in: deposit; coins out: withdrawal)."""
        rows = []
        for transaction in provider._crypto_btcpay_wallet_transactions():
            if transaction.get("status") not in (None, "Confirmed"):
                continue
            when = from_unix_seconds(transaction.get("timestamp"))
            if not when or not since <= when <= until:
                continue
            amount = as_text(transaction.get("amount"), "")
            rows.append(
                {
                    "reference": as_text(transaction.get("transactionHash"), ""),
                    "time": transaction.get("timestamp"),
                    "kind": "withdrawal" if amount.startswith("-") else "deposit",
                    "asset": "BTC",
                    "quantity": amount,
                    "fee": "0",
                    "raw": transaction,
                }
            )
        return rows
