# Copyright (C) 2024 Susanna Fort <susannafm@gmail.com>, ndeet
# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

import pprint

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round, urls

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.const import CURRENCY_MINOR_UNITS
from odoo.addons.payment.logging import get_payment_logger

from .libs.greenfield_client import GreenfieldError

_logger = get_payment_logger(__name__)

_RETURN_PATH = "/payment/btcpay/return"


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    btcpay_invoiceId = fields.Char("Invoice Id")
    btcpay_txid = fields.Char(
        "BTCPay Reference",
        help="Currently holds the checkout link of the BTCPay invoice, "
        "not an on-chain transaction id.",
    )
    btcpay_status = fields.Char("Transaction Status")
    btcpay_refund_link = fields.Char(
        string="Refund Claim Link",
        copy=False,
        help="BTCPay refunds are pull payments: the customer must open this "
        "link and enter a destination (on-chain address or Lightning) to "
        "claim the refund. Send the link to the customer after creating "
        "the refund.",
    )

    def _get_specific_rendering_values(self, processing_values):
        """Override of payment to return BTCPay-specific rendering values.

        The redirect form only needs to carry the transaction reference and an
        access token bound to it: the BTCPay invoice is built server-side (see
        the checkout controller) from the transaction, so no amount, currency
        or buyer data is sent through the browser, and only the browser that
        received the form can start the checkout.

        Note: self.ensure_one() from `_get_processing_values`

        :param dict processing_values: The generic and specific processing values
        :return: The dict of provider-specific rendering values
        :rtype: dict
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != "btcpayserver":
            return res

        return {
            "api_url": "/btcpay/checkout",
            "reference": self.reference,
            "access_token": self._btcpay_checkout_access_token(),
        }

    def _btcpay_invoice_request_values(self):
        """Return the body of the create-invoice request of this transaction.

        The checkout route sends it as is; modules extend it (payment methods,
        expiration, metadata). Amount and currency always come from the
        transaction, never from the browser.

        :return: The keyword arguments of ``GreenfieldClient.create_invoice``:
                 ``amount``, ``currency``, ``metadata`` and ``checkout``.
        :rtype: dict
        """
        self.ensure_one()
        return {
            "amount": self.amount,
            "currency": self.currency_id.name,
            "metadata": {"orderId": self.reference},
            "checkout": {
                "redirectURL": urls.urljoin(
                    self.provider_id.get_base_url(), _RETURN_PATH
                ),
                "redirectAutomatically": True,
            },
        }

    def _btcpay_invoice_reusable(self, invoice):
        """Tell whether the checkout may send the customer back to the stored
        BTCPay invoice, which is still payable. Modules refuse it when the
        invoice no longer matches what they would create now.

        :param dict invoice: The stored invoice, as fetched from BTCPay.
        :rtype: bool
        """
        self.ensure_one()
        return True

    def _btcpay_checkout_access_token(self):
        """Return the token that allows the checkout of this transaction."""
        self.ensure_one()
        return payment_utils.generate_access_token(
            "btcpay_checkout", self.id, self.reference, env=self.env
        )

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        """Override of payment to extract the transaction reference from BTCPay
        data.

        :param str provider_code: The code of the provider handling the transaction.
        :param dict payment_data: The payment data sent by the provider.
        :return: The transaction reference.
        :rtype: str
        """
        if provider_code != "btcpayserver":
            return super()._extract_reference(provider_code, payment_data)

        return payment_data.get("reference")

    def _extract_amount_data(self, payment_data):
        """Override of payment to return the invoice amount and currency.

        The amount and currency are read back from BTCPay on notification and
        returned here so that the generic amount validation compares them
        against the transaction. This prevents a tampered or mismatched invoice
        from confirming the transaction (and thus the order).

        :param dict payment_data: The payment data sent by the provider.
        :return: The amount data.
        :rtype: dict
        """
        if self.provider_code != "btcpayserver":
            return super()._extract_amount_data(payment_data)

        try:
            amount = float(payment_data.get("amount"))
        except (TypeError, ValueError):
            amount = None
        return {
            "amount": amount,
            "currency_code": payment_data.get("currency"),
        }

    def _btcpay_amount_matches(self, payment_data):
        """Tell whether the amount and currency of the payment data match the
        transaction, with the same rounding as the generic amount validation.
        """
        self.ensure_one()
        amount_data = self._extract_amount_data(payment_data)
        amount = amount_data["amount"]
        if not amount or amount_data["currency_code"] != self.currency_id.name:
            return False
        precision_digits = CURRENCY_MINOR_UNITS.get(
            self.currency_id.name, self.currency_id.decimal_places
        )
        tx_amount = float_round(
            self.amount, precision_digits=precision_digits, rounding_method="DOWN"
        )
        return self.currency_id.compare_amounts(amount, tx_amount) == 0

    def _apply_updates(self, payment_data):
        """Override of payment to process the transaction based on BTCPay data.

        Greenfield invoices have a two-axis state: ``status`` (New, Processing,
        Settled, Expired, Invalid) and ``additionalStatus`` (None, PaidPartial,
        PaidLate, PaidOver, Marked, Invalid). Both are always evaluated
        together; edge cases (partial, late and over payments) must never
        auto-confirm silently and always leave an explicit message for the
        operator.

        Note: self.ensure_one() from `_process`

        :param dict payment_data: The payment data sent by the provider.
        :return: None
        """
        if self.provider_code != "btcpayserver":
            return super()._apply_updates(payment_data)

        _logger.info("BTCPay _apply_updates: %s", pprint.pformat(payment_data))

        if not payment_data.get("reference"):
            raise ValidationError(
                self.env._("BTCPay: Received payment data with missing reference.")
            )

        # The generic validation sets the transaction in error when the amount
        # or currency differs, but only from draft, pending or authorized: a
        # later notification of the same invoice would find the transaction in
        # error and confirm it. A mismatching invoice never changes the state.
        if not self._btcpay_amount_matches(payment_data):
            _logger.warning(
                "BTCPay: ignored the status of invoice %s for transaction %s: its "
                "amount or currency does not match the transaction",
                payment_data.get("invoiceID"),
                self.reference,
            )
            return

        # Keep both external-reference fields bound to the authenticated
        # BTCPay invoice. The controller validates this identity before
        # entering `_process`.
        if invoice_id := payment_data.get("invoiceID"):
            self.btcpay_invoiceId = invoice_id
            self.provider_reference = invoice_id
        if payment_data.get("txid"):
            self.btcpay_txid = payment_data["txid"]
        status = (payment_data.get("status") or "").strip()
        additional = (payment_data.get("additionalStatus") or "").strip()
        if additional in ("", "None"):
            additional = ""
        self.btcpay_status = f"{status}/{additional}" if additional else status

        self._btcpay_apply_status(status, additional)
        if self.state == "done":
            self._btcpay_sync_order_payment_method()

    def _btcpay_apply_status(self, status, additional):
        """Move the transaction to the state of the BTCPay invoice status."""
        if status == "Processing":
            self._set_pending(
                state_message=self.env._(
                    "BTCPay: Payment seen in mempool, waiting for confirmations."
                )
            )
        elif status == "Settled":
            if additional == "PaidOver":
                message = self.env._(
                    "BTCPay: Invoice settled, but the customer overpaid - manual "
                    "review required."
                )
                if self._set_done(state_message=message):
                    self._log_message_on_linked_documents(message)
            elif additional == "Marked":
                self._set_done(
                    state_message=self.env._(
                        "BTCPay: Invoice settled (manually marked as settled in "
                        "BTCPay)."
                    )
                )
            else:
                self._set_done()
        elif status == "Expired":
            if additional in ("PaidPartial", "PaidLate"):
                # A payment arrived although the invoice expired: it may be
                # incomplete (partial) or late. Never auto-confirm; the
                # operator decides (e.g. refund or manual confirmation). The
                # message of a canceled transaction is logged on its documents.
                self._set_canceled(
                    state_message=self.env._(
                        "BTCPay: The invoice expired but a payment was received "
                        "(%(status)s) - manual review required.",
                        status=additional,
                    )
                )
            else:
                self._set_canceled(
                    state_message=self.env._("BTCPay: Invoice status: Expired.")
                )
        elif status == "Invalid":
            self._set_error(
                self.env._(
                    "BTCPay: Received data with invalid payment status: Invalid."
                )
            )
        elif status == "New":
            pass  # Invoice created on BTCPay, waiting for the buyer to pay.
        else:
            _logger.warning(
                "Received data with unknown payment status (%s/%s) for transaction "
                "with reference %s",
                status,
                additional,
                self.reference,
            )
            self._set_error(
                self.env._(
                    "BTCPay: Received data with unknown payment status: %(status)s.",
                    status=f"{status}/{additional}" if additional else status,
                )
            )

    def _send_refund_request(self):
        """Override of payment to create the refund on BTCPay.

        BTCPay refunds are pull payments, not direct transfers: the API call
        creates a pull payment for the invoice and returns a claim link that
        the customer must open to receive the money (on-chain address or
        Lightning). The refund transaction is therefore set to `pending`
        until the payout webhooks report the completion.

        The pull payment id is stored in `provider_reference` so the payout
        webhooks (PayoutCreated/PayoutApproved/PayoutUpdated) can match this
        refund transaction.

        Note: self.ensure_one() from `_refund`

        :return: None
        """
        if self.provider_code != "btcpayserver":
            return super()._send_refund_request()

        self.ensure_one()
        source_tx = self.source_transaction_id
        if not source_tx or not source_tx.btcpay_invoiceId:
            raise ValidationError(
                self.env._(
                    "BTCPay: The original transaction has no BTCPay invoice to refund."
                )
            )

        # Duplicate/overlapping refund guard: the refund action only checks
        # that the source transaction is done, so a double submission would
        # create a second pull payment (and a second claim link) on the same
        # invoice. Refuse while refund transactions that are still
        # draft/pending or already done cover the requested amount. Canceled
        # or failed refunds do not block a retry, and BTCPay remains the final
        # authority on the refundable amount.
        #
        # Serialize on the source transaction first: without the lock, two
        # concurrent submissions could both pass the amount check before
        # either commits (check-then-act race). The lock is held until the
        # database transaction ends, so the loser re-reads the winner's
        # refund and is refused.
        self.env.cr.execute(
            "SELECT id FROM payment_transaction WHERE id = %s FOR UPDATE",
            [source_tx.id],
        )
        existing_refunds = self.search(
            [
                ("source_transaction_id", "=", source_tx.id),
                ("operation", "=", "refund"),
                ("state", "in", ("draft", "pending", "done")),
                ("id", "!=", self.id),
            ]
        )
        already_refunded = -sum(existing_refunds.mapped("amount"))
        currency = source_tx.currency_id
        remaining = source_tx.amount - already_refunded
        if (
            currency.compare_amounts(remaining, 0.0) <= 0
            or currency.compare_amounts(-self.amount, remaining) > 0
        ):
            raise ValidationError(
                self.env._(
                    "BTCPay: The refund cannot be created: only %(amount)s remain "
                    "refundable on this transaction (other refunds are already "
                    "pending or completed).",
                    amount=currency.format(max(remaining, 0.0)),
                )
            )

        # A refund transaction has a negative amount; refunds of the full
        # paid amount use the configured variant, partial refunds a custom
        # amount in the transaction currency.
        full_refund = (
            self.currency_id.compare_amounts(-self.amount, source_tx.amount) == 0
        )
        if full_refund:
            payload = {"refundVariant": self.provider_id.btcpay_refund_variant}
        else:
            payload = {
                "refundVariant": "Custom",
                "customAmount": str(-self.amount),
                "customCurrency": self.currency_id.name,
            }

        client = self.provider_id._btcpay_client()
        # BTCPay requires payout methods that are available for the original
        # invoice; without them it falls back to the store's default payout
        # method, which is often unset (422). Pass the store's enabled
        # methods that have a payout handler (ids ending in -CHAIN/-LN, for
        # any currency of the store; e.g. BTC-LNURL is a payment method
        # without payout support and would be rejected), so BTCPay can pick
        # the closest match to what the invoice was actually paid with.
        try:
            store_methods = client.get_store_payment_methods()
        except GreenfieldError as error:
            store_methods = None
            _logger.warning(
                "BTCPay: could not list store payment methods for the refund: %s",
                error,
            )
        if isinstance(store_methods, list):
            payout_method_ids = [
                method.get("paymentMethodId")
                for method in store_methods
                if isinstance(method, dict)
                and method.get("enabled")
                and method.get("paymentMethodId")
                and method["paymentMethodId"].endswith(("-CHAIN", "-LN"))
            ]
            if payout_method_ids:
                payload["payoutMethods"] = payout_method_ids
        try:
            refund = client.refund_invoice(source_tx.btcpay_invoiceId, payload)
        except GreenfieldError as error:
            raise ValidationError(
                self.env._(
                    "BTCPay: The refund request failed: %(error)s", error=str(error)
                )
            ) from error

        pull_payment_id = refund.get("id") if isinstance(refund, dict) else None
        claim_link = refund.get("viewLink") if isinstance(refund, dict) else None
        if not pull_payment_id or not claim_link:
            raise ValidationError(
                self.env._(
                    "BTCPay: The refund response is missing the pull payment id or "
                    "claim link."
                )
            )

        self.write(
            {
                "provider_reference": pull_payment_id,
                "btcpay_refund_link": claim_link,
            }
        )
        self._set_pending(
            state_message=self.env._(
                "BTCPay: Refund pull payment created, waiting for the customer to "
                "claim it via the refund link (see the Refund Claim Link field)."
            )
        )
        _logger.info(
            "BTCPay: refund pull payment %s created for transaction %s "
            "(source invoice %s)",
            pull_payment_id,
            self.reference,
            source_tx.btcpay_invoiceId,
        )

    def _btcpay_sync_order_payment_method(self):
        """Default the sale orders' "Payment Method" to the provider's journal
        method line after a successful payment.

        Sale orders leave ``preferred_payment_method_line_id`` empty unless the
        partner has a default inbound payment method line, so the later invoice
        payment registration has no method preselected. When the payment
        actually settled through BTCPay, defaulting it to the provider's method
        line (never overwriting a manual choice) books the payment on the
        provider's outstanding account automatically.
        """
        self.ensure_one()
        if "sale_order_ids" not in self._fields:
            return  # sale module not installed
        method_line = self.env["account.payment.method.line"].search(
            [("payment_provider_id", "=", self.provider_id.id)], limit=1
        )
        if not method_line:
            return
        orders = self.sale_order_ids.filtered(
            lambda o: not o.preferred_payment_method_line_id
        )
        if orders:
            orders.preferred_payment_method_line_id = method_line
            _logger.info(
                "BTCPay: defaulted payment method to %s on orders %s",
                method_line.display_name,
                ", ".join(orders.mapped("name")),
            )
