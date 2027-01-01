# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""What BTCPay reports for a transaction, as the lines of the contract of
``payment_crypto_receipt`` (spec R40, R49, R50)."""

from odoo import api, models
from odoo.exceptions import UserError

from .btcpay_networks import btcpay_network
from .source_results import as_text


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    # ------------------------------------------------------------------
    # messages (R4)
    @api.model
    def _crypto_btcpay_message_currency(self, invoice_currency, payment_currency):
        return self.env._(
            "The currency of the BTCPay invoice (%(invoice)s) does not match the "
            "payment's (%(payment)s).",
            invoice=invoice_currency,
            payment=payment_currency,
        )

    @api.model
    def _crypto_btcpay_message_network(self, method_id):
        return self.env._(
            "The network of BTCPay payment method %s is not known.", method_id
        )

    # ------------------------------------------------------------------
    # R40, R49
    def _crypto_receipt_lines(self):
        """R49: for a BTCPay transaction, one line per settled payment of the
        BTCPay invoice whose id is the transaction's provider reference.
        Raises ``UserError`` (the receipt then waits, R39) when BTCPay does
        not answer or its answer cannot be used."""
        if self.provider_code != "btcpayserver":
            return super()._crypto_receipt_lines()
        self.ensure_one()
        if self.operation in ("refund", "validation") or not self.provider_reference:
            return []
        provider = self.provider_id
        invoice_id = self.provider_reference
        invoice = provider._crypto_btcpay_invoice(invoice_id)
        currency = as_text(invoice.get("currency"), "").upper()
        if currency != self.currency_id.name:
            raise UserError(
                self._crypto_btcpay_message_currency(
                    currency or "?", self.currency_id.name
                )
            )
        methods = provider._crypto_btcpay_payment_methods(invoice_id)
        return self._crypto_btcpay_lines(invoice_id, methods)

    @api.model
    def _crypto_btcpay_payments(self, methods, strict=True, settled_only=False):
        """The payments of BTCPay payment methods that count, as ``(method,
        payment, coin, network, first)``: the settled ones (R49) and, unless
        ``settled_only``, those still processing, which are not final yet
        (R40: the receipt waits for them). ``first`` is true for the first
        settled payment of its method. A method whose network is not known
        is refused (``strict``) or left out."""
        wanted = ("Settled",) if settled_only else ("Settled", "Processing")
        for method in methods:
            payments = [
                payment
                for payment in method.get("payments") or []
                if isinstance(payment, dict) and payment.get("status") in wanted
            ]
            if not payments:
                continue
            coin = as_text(method.get("currency"), "").upper()
            method_id = as_text(method.get("paymentMethodId"), "")
            network = btcpay_network(coin, method_id)
            if not network:
                if strict:
                    raise UserError(
                        self._crypto_btcpay_message_network(method_id or coin or "?")
                    )
                continue
            first = True
            for payment in payments:
                settled = payment.get("status") == "Settled"
                yield method, payment, coin, network, settled and first
                first = first and not settled

    @api.model
    def _crypto_btcpay_lines(self, invoice_id, methods, strict=True):
        """R49: the lines of R40 for the payments of an invoice."""
        lines = []
        for method, payment, coin, network, first in self._crypto_btcpay_payments(
            methods, strict=strict
        ):
            payment_id = as_text(payment.get("id"), "")
            refs = {"invoice": invoice_id, "payment": payment_id}
            if network != "lightning" and payment_id:
                # on-chain: BTCPay's payment id is "<txid>-<output>"
                refs["txid"] = payment_id.split("-", 1)[0]
            received = payment.get("receivedDate")
            lines.append(
                {
                    "coin": coin,
                    "network": network,
                    "quantity": as_text(payment.get("value"), ""),
                    "price": as_text(method.get("rate"), ""),
                    "price_time": received,
                    "received_time": received,
                    # a self-hosted BTCPay keeps no fee
                    "processor_fee_quantity": "0",
                    "surcharge_quantity": as_text(method.get("paymentMethodFee"))
                    if first
                    else "0",
                    "place_key": f"{coin}:{network}",
                    "refs": refs,
                    "final": payment.get("status") == "Settled",
                    # R50: for information only, on the movement
                    "btcpay_fee": as_text(payment.get("fee")),
                }
            )
        return lines

    # ------------------------------------------------------------------
    # R50: the payment's fee, kept on the movement
    def _crypto_parse_line(self, line, index):
        item = super()._crypto_parse_line(line, index)
        if line.get("btcpay_fee") not in (None, False, ""):
            item["btcpay_fee"] = str(line["btcpay_fee"])
        return item

    def _crypto_movement_vals(self, item, kind, **values):
        vals = super()._crypto_movement_vals(item, kind, **values)
        if kind == "receipt" and item.get("btcpay_fee"):
            vals["btcpay_payment_fee"] = item["btcpay_fee"]
        return vals
