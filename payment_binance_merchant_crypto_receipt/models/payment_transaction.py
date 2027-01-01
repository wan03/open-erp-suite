# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What Binance Pay reports for a paid order, as the line of the contract of
``payment_crypto_receipt`` (spec R40, R51)."""

from datetime import datetime, timezone
from decimal import Decimal

from odoo import models

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    to_decimal,
)
from odoo.addons.payment_binance_merchant import const

from .source_results import as_text

# R51: the order was paid (and may have been refunded since: a refund is a
# transaction of its own, R46)
PAID_STATUSES = const.STATUS_PAID
PRICE_PLACES = Decimal(1).scaleb(-18)


def from_milliseconds(value):
    """A naive UTC datetime from Binance's Unix milliseconds, or None."""
    try:
        return datetime.fromtimestamp(int(value) / 1000, timezone.utc).replace(
            tzinfo=None
        )
    except (TypeError, ValueError, OverflowError, OSError):
        return None


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _crypto_receipt_lines(self):
        """R51: for a Binance Pay transaction, the line of its order, from
        the order query with the transaction's ``prepayId``. Nothing for an
        order in money. Raises ``UserError`` (the receipt then waits, R39)
        when Binance Pay does not answer or refuses."""
        if self.provider_code != const.PROVIDER_CODE:
            return super()._crypto_receipt_lines()
        self.ensure_one()
        if self.operation in ("refund", "validation") or not self.provider_reference:
            return []
        data = self.provider_id._crypto_binance_order(self.provider_reference)
        line = self._crypto_binance_line(data)
        return [line] if line else []

    def _crypto_binance_is_money(self, code):
        """R51: an order currency that is a currency of the books, and not a
        crypto asset of the ledger, is money."""
        if not code:
            return False
        if (
            self.env["account.crypto.coin"]
            .sudo()
            .with_context(active_test=False)
            .search_count([("code", "=", code)], limit=1)
        ):
            return False
        return bool(
            self.env["res.currency"]
            .sudo()
            .with_context(active_test=False)
            .search_count([("name", "=", code)], limit=1)
        )

    def _crypto_binance_price(self, code, order_amount):
        """R51, Q9: the price the provider used to turn the document amount
        into the order amount, in the transaction's currency per coin: 1 when
        the order is in the document's currency, else the document amount
        over the order amount."""
        if code == self.currency_id.name:
            return "1"
        try:
            order = to_decimal(order_amount)
        except ValueError:
            return ""
        if order <= 0:
            return ""
        price = CONTEXT.divide(to_decimal(self.amount), order).quantize(PRICE_PLACES)
        return format(price.normalize(), "f")

    def _crypto_binance_line(self, data):
        """R51: the R40 line of an order query's ``data``, or None for an
        order in money."""
        self.ensure_one()
        code = as_text(data.get("currency"), "").upper()
        if self._crypto_binance_is_money(code):
            return None
        amount = data.get("orderAmount")
        if amount in (None, ""):
            amount = data.get("totalFee")
        quantity = as_text(amount, "")
        received = from_milliseconds(data.get("transactTime"))
        prepay_id = as_text(data.get("prepayId"), "") or self.provider_reference
        return {
            "coin": code,
            "network": "internal",
            "quantity": quantity,
            "price": self._crypto_binance_price(code, quantity),
            "price_time": from_milliseconds(data.get("createTime")) or received,
            "received_time": received,
            "processor_fee_quantity": as_text(data.get("commission")),
            "surcharge_quantity": "0",
            "place_key": f"{code}:internal",
            "refs": {
                key: value
                for key, value in (
                    ("order", prepay_id),
                    ("payment", as_text(data.get("transactionId"), "")),
                    ("invoice", as_text(data.get("merchantTradeNo"), "")),
                )
                if value
            },
            "final": data.get("status") in PAID_STATUSES,
        }
