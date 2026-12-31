# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_btcpay_coins.models.payment_method import GENERIC_CODE
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    GreenfieldError,
)

_logger = get_payment_logger(
    __name__,
    sensitive_keys=[
        "apiKey",
        "secret",
        "btcpay_api_key",
        "btcpay_webhook_secret",
        "Authorization",
    ],
)

REFUND_IN_PROGRESS_STATES = ("draft", "pending", "authorized")


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    btcpay_refund_task_ids = fields.One2many(
        "payment.btcpay.refund.task",
        "refund_transaction_id",
        string="Crypto refund tasks",
    )

    # === COIN OF A PAYMENT === #

    def _btcpay_refund_coin(self):
        """The coin that received the money (R47: the main method of a payment
        made with the generic method)."""
        self.ensure_one()
        coin = self.payment_method_id
        if coin.code == GENERIC_CODE and self.btcpay_method_code:
            coin = (
                self.env["payment.method"]._btcpay_coin_of_method_code(
                    self.btcpay_method_code
                )
                or coin
            )
        return coin

    def _btcpay_payout_method(self):
        """R80: BTCPay's payout id of the coin the customer used (BTC-CHAIN
        or BTC-LN)."""
        self.ensure_one()
        codes = self._btcpay_refund_coin()._btcpay_method_code_list()
        return codes[0] if codes else None

    # === NO DOUBLE REFUND (R87) === #

    def _btcpay_lock(self):
        """Lock the transactions until the database transaction ends, so that
        of two people refunding the same payment at once the second waits for
        the first and then sees its refund."""
        if not self:
            return
        self.flush_recordset()
        self.env.cr.execute(
            "SELECT id FROM payment_transaction WHERE id IN %s FOR UPDATE",
            [tuple(self.ids)],
        )
        self.invalidate_recordset()

    def _btcpay_refund_in_progress(self, exclude=None):
        """R87 (5): whether a refund of this payment is under way: a refund
        transaction not yet final, an open refund task, or a review whose
        money BTCPay is returning."""
        self.ensure_one()
        Tx = self.env["payment.transaction"].sudo()
        domain = [
            ("source_transaction_id", "=", self.id),
            ("operation", "=", "refund"),
            ("state", "in", REFUND_IN_PROGRESS_STATES),
        ]
        if exclude:
            domain.append(("id", "not in", exclude.ids))
        if Tx.search_count(domain, limit=1):
            return True
        Task = self.env["payment.btcpay.refund.task"].sudo()
        if Task.search_count(
            [
                ("source_transaction_id", "=", self.id),
                ("state", "in", ("waiting_address", "ready")),
            ],
            limit=1,
        ):
            return True
        return bool(
            self.env["payment.btcpay.review"]
            .sudo()
            .search_count(
                [("transaction_id", "=", self.id), ("state", "=", "refunding")],
                limit=1,
            )
        )

    def _btcpay_refund_in_progress_message(self):
        return self.env._("There is already a refund in progress for this payment.")

    def _refund(self, amount_to_refund=None):
        """R87 (5): refuse a refund while another one of the payment is under
        way, before anything is created or sent to BTCPay."""
        if self.provider_code == "btcpayserver":
            self.ensure_one()
            self._btcpay_lock()
            if self._btcpay_refund_in_progress():
                raise UserError(self._btcpay_refund_in_progress_message())
        return super()._refund(amount_to_refund=amount_to_refund)

    # === REFUND ROUTES (R79, R80, R92) === #

    def _send_refund_request(self):
        """R80: route ``btcpay`` lets the base create the pull payment, paid
        with the coin's payout method only, and emails the claim link; route
        ``manual`` makes no BTCPay call and creates a refund task. R92: when
        BTCPay refuses with a 4xx answer, a refund task is created instead."""
        if self.provider_code != "btcpayserver":
            return super()._send_refund_request()
        self.ensure_one()
        source = self.source_transaction_id
        if source and source.btcpay_refund_route == "manual":
            self._btcpay_create_refund_task()
            return None
        payout = source._btcpay_payout_method() if source else None
        tx = self.with_context(btcpay_refund_payout_methods=[payout] if payout else [])
        try:
            super(PaymentTransaction, tx)._send_refund_request()
        except ValidationError as error:
            cause = error.__cause__
            if isinstance(cause, GreenfieldError) and 400 <= (cause.status or 0) < 500:
                _logger.info(
                    "BTCPay refused the refund %s (HTTP %s); a refund by hand is "
                    "created",
                    self.reference,
                    cause.status,
                )
                self._btcpay_create_refund_task(fallback=True)
                return None
            raise
        if self.state == "pending" and self.btcpay_refund_link:
            self._btcpay_send_mail("payment_btcpay_refund.mail_template_refund_claim")
        return None

    def _btcpay_create_refund_task(self, fallback=False):
        """R80 (route manual), R92: the task of this refund transaction."""
        self.ensure_one()
        source = self.source_transaction_id
        variant = source.provider_id.btcpay_refund_variant
        task = (
            self.env["payment.btcpay.refund.task"]
            .sudo()
            .create(
                {
                    "company_id": source.company_id.id,
                    "payment_method_id": source._btcpay_refund_coin().id,
                    "partner_id": source.partner_id.id,
                    "partner_email": source.partner_email,
                    "source_transaction_id": source.id,
                    "refund_transaction_id": self.id,
                    "currency_id": self.currency_id.id,
                    "amount": -self.amount,
                    "basis": "crypto_amount"
                    if variant == "RateThen"
                    else "document_amount",
                }
            )
        )
        if fallback:
            message = self.env._(
                "BTCPay could not create the refund; a refund by hand was created."
            )
        else:
            message = self.env._("Refund by hand: waiting for the customer's address.")
        self._set_pending(state_message=message)
        task._btcpay_send_mail(
            "payment_btcpay_refund.mail_template_refund_address_request"
        )
        return task

    def _btcpay_send_mail(self, xmlid):
        """Send the template to the customer, or to the address a visitor gave
        (a payment made by the website's public partner)."""
        template = self.env.ref(xmlid, raise_if_not_found=False)
        if not template:
            return
        for tx in self:
            source = tx.source_transaction_id or tx
            if tx.partner_id.email:
                template.sudo().send_mail(tx.id)
            elif tx.partner_email or source.partner_email:
                template.sudo().send_mail(
                    tx.id,
                    email_values={
                        "email_to": tx.partner_email or source.partner_email,
                        "recipient_ids": [],
                    },
                )

    # === PAYOUT WEBHOOKS (R80) === #

    @api.model
    def _btcpay_payout_cancelled(self, refund_txs):
        """R80: tell the review responsible that BTCPay cancelled the payout
        of a refund, once per refund."""
        for refund in refund_txs:
            source = refund.source_transaction_id
            target = source.payment_id or source.invoice_ids[:1]
            if not target:
                continue
            user = (
                refund.provider_id.btcpay_review_user_id
                or self.env.ref("base.user_admin", raise_if_not_found=False)
                or self.env.user
            )
            lang = user.lang or refund._btcpay_staff_lang()
            summary = self.with_context(lang=lang).env._(
                "The refund %(reference)s was cancelled in BTCPay",
                reference=refund.reference,
            )
            existing = (
                self.env["mail.activity"]
                .sudo()
                .search_count(
                    [
                        ("res_model", "=", target._name),
                        ("res_id", "=", target.id),
                        ("summary", "=", summary),
                    ],
                    limit=1,
                )
            )
            if not existing:
                target.sudo().activity_schedule(
                    "mail.mail_activity_data_todo", summary=summary, user_id=user.id
                )
