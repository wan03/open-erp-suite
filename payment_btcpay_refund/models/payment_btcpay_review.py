# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

import json
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.payment.logging import get_payment_logger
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

RETURNABLE_KINDS = ("underpaid", "late", "unconfirmed", "orphan", "overpaid")
# Payout states of BTCPay after which no money leaves the store any more.
FINAL_PAYOUT_STATES = ("Completed", "Cancelled")


class PaymentBtcpayReview(models.Model):
    _inherit = "payment.btcpay.review"

    btcpay_refund_pull_payment_id = fields.Char(
        string="BTCPay refund", readonly=True, copy=False, index=True
    )
    btcpay_refund_link = fields.Char(
        string="Refund claim link", readonly=True, copy=False
    )
    btcpay_refund_route = fields.Selection(
        related="transaction_id.btcpay_refund_route", string="Refund route"
    )
    btcpay_refund_amount = fields.Monetary(
        string="Amount to return", compute="_compute_btcpay_refund_amount"
    )
    btcpay_refund_task_ids = fields.One2many(
        "payment.btcpay.refund.task", "review_id", string="Crypto refunds"
    )
    btcpay_payout_states = fields.Text(
        string="Payout states",
        readonly=True,
        copy=False,
        help="The last state BTCPay reported for each payout of the refund's "
        "claim link.",
    )
    btcpay_payout_in_progress = fields.Boolean(
        string="Payout in progress",
        compute="_compute_btcpay_payout_in_progress",
    )
    btcpay_closed_by_hand = fields.Boolean(
        string="Closed by hand", readonly=True, copy=False
    )

    @api.depends("kind", "amount_difference", "amount_received")
    def _compute_btcpay_refund_amount(self):
        for review in self:
            review.btcpay_refund_amount = (
                review.amount_difference
                if review.kind == "overpaid"
                else review.amount_received
            )

    @api.depends("btcpay_payout_states")
    def _compute_btcpay_payout_in_progress(self):
        for review in self:
            review.btcpay_payout_in_progress = bool(
                review._btcpay_payouts_in_progress()
            )

    def _btcpay_payouts(self):
        """The payouts of the refund's claim link: {payout id: last state}."""
        self.ensure_one()
        try:
            payouts = json.loads(self.btcpay_payout_states or "{}")
        except ValueError:
            return {}
        return payouts if isinstance(payouts, dict) else {}

    def _btcpay_payouts_in_progress(self):
        """The states of the payouts that BTCPay has not finished or
        cancelled."""
        self.ensure_one()
        return sorted(
            {
                state
                for state in self._btcpay_payouts().values()
                if state not in FINAL_PAYOUT_STATES
            }
        )

    def _btcpay_crypto_to_return(self):
        """R88: the crypto received, or for an overpaid payment the excess
        (paid minus due)."""
        self.ensure_one()
        paid = Decimal(str(self.crypto_paid or 0.0))
        if self.kind == "overpaid":
            paid -= Decimal(str(self.crypto_due or 0.0))
        return float(max(paid, Decimal(0)))

    def _btcpay_can_return(self):
        self.ensure_one()
        if self.state != "open" or self.kind not in RETURNABLE_KINDS:
            return False
        if self.kind == "overpaid":
            return True
        return not self.credited_transaction_id and self.amount_received > 0

    # === «Devolver lo recibido», «Devolver el exceso» (R88) === #

    def action_btcpay_refund(self):
        self._btcpay_check_manager()
        for review in self.sudo():
            review._btcpay_return_money()
        return True

    def _btcpay_lock(self):
        self.flush_recordset()
        self.env.cr.execute(
            "SELECT id FROM payment_btcpay_review WHERE id IN %s FOR UPDATE",
            [tuple(self.ids)],
        )
        self.invalidate_recordset()

    def _btcpay_return_money(self):
        self.ensure_one()
        tx = self.transaction_id
        self._btcpay_lock()
        if self.state == "refunding":
            raise UserError(tx._btcpay_refund_in_progress_message())
        if not self._btcpay_can_return():
            raise UserError(self.env._("This review cannot take this decision."))
        tx._btcpay_lock()
        if tx._btcpay_refund_in_progress():
            raise UserError(tx._btcpay_refund_in_progress_message())
        if tx.btcpay_refund_route == "btcpay" and tx.btcpay_invoiceId:
            self._btcpay_return_through_btcpay()
        else:
            self._btcpay_create_refund_task()
        self._btcpay_decided("refunding")

    def _btcpay_return_through_btcpay(self):
        """R88 route btcpay: a refund of the BTCPay invoice, in the crypto
        received (RateThen) or the excess (OverpaidAmount). R92: a 4xx answer
        falls back to a refund by hand."""
        tx = self.transaction_id
        payload = {
            "refundVariant": "OverpaidAmount" if self.kind == "overpaid" else "RateThen"
        }
        payout = tx._btcpay_payout_method()
        if payout:
            payload["payoutMethods"] = [payout]
        client = tx.provider_id._btcpay_client()
        try:
            answer = client.refund_invoice(tx.btcpay_invoiceId, payload)
        except GreenfieldError as error:
            if 400 <= (error.status or 0) < 500:
                _logger.info(
                    "BTCPay refused the refund of review %s (HTTP %s); a refund by "
                    "hand is created",
                    self.name,
                    error.status,
                )
                self._btcpay_create_refund_task()
                self.message_post(
                    body=self.with_context(lang=tx._btcpay_staff_lang()).env._(
                        "BTCPay could not create the refund; a refund by hand was "
                        "created."
                    )
                )
                return
            _logger.warning("BTCPay: the refund of review %s failed", self.name)
            raise UserError(
                self.env._(
                    "BTCPay could not be reached to create the refund. Try again later."
                )
            ) from error
        pull_payment = answer.get("id") if isinstance(answer, dict) else None
        link = answer.get("viewLink") if isinstance(answer, dict) else None
        if not pull_payment or not link:
            raise UserError(
                self.env._("BTCPay's answer has no refund id or claim link.")
            )
        self.write(
            {"btcpay_refund_pull_payment_id": pull_payment, "btcpay_refund_link": link}
        )
        self._btcpay_send_review_mail(
            "payment_btcpay_refund.mail_template_review_refund_claim"
        )

    def _btcpay_create_refund_task(self):
        """R88 route manual: a task whose crypto amount is fixed."""
        tx = self.transaction_id
        coin = tx._btcpay_refund_coin()
        Task = self.env["payment.btcpay.refund.task"].sudo()
        task = Task.create(
            {
                "company_id": tx.company_id.id,
                "payment_method_id": coin.id,
                "partner_id": tx.partner_id.id,
                "partner_email": tx.partner_email,
                "source_transaction_id": tx.id,
                "review_id": self.id,
                "currency_id": tx.currency_id.id,
                "amount": self.btcpay_refund_amount,
                "basis": "crypto_amount",
                "crypto_amount_fixed": Task._btcpay_round_down_for(
                    coin, self._btcpay_crypto_to_return()
                ),
            }
        )
        task._btcpay_send_mail(
            "payment_btcpay_refund.mail_template_refund_address_request"
        )
        return task

    def _btcpay_send_review_mail(self, xmlid):
        template = self.env.ref(xmlid, raise_if_not_found=False)
        if not template:
            return
        tx = self.transaction_id
        if self.partner_id.email:
            template.sudo().send_mail(self.id)
        elif tx.partner_email:
            template.sudo().send_mail(
                self.id,
                email_values={"email_to": tx.partner_email, "recipient_ids": []},
            )

    # === PAYOUTS (R88) === #

    def _btcpay_payout_update(self, payout_state, payout_id=None):
        """A payout of the review's refund changed state in BTCPay."""
        for review in self:
            review._btcpay_lock()
            if isinstance(payout_id, str) and payout_id and payout_state:
                payouts = review._btcpay_payouts()
                payouts[payout_id] = payout_state
                review.btcpay_payout_states = json.dumps(payouts, sort_keys=True)
            if review.btcpay_closed_by_hand and payout_state == "Completed":
                review._btcpay_paid_after_close()
                continue
            if review.state != "refunding":
                continue  # a repeated or late webhook
            lang = review.transaction_id._btcpay_staff_lang()
            if payout_state == "Completed":
                review.write({"state": "closed"})
                review.message_post(
                    body=review.with_context(lang=lang).env._(
                        "BTCPay sent the refund to the customer."
                    )
                )
            elif payout_state == "Cancelled":
                user = review.provider_id.btcpay_review_user_id or self.env.ref(
                    "base.user_admin", raise_if_not_found=False
                )
                summary = review.with_context(lang=user.lang or lang).env._(
                    "The refund %(reference)s was cancelled in BTCPay",
                    reference=review.name,
                )
                if not review.activity_ids.filtered(
                    lambda a, s=summary: a.summary == s
                ):
                    review.activity_schedule(
                        "mail.mail_activity_data_todo",
                        summary=summary,
                        user_id=(user or self.env.user).id,
                    )

    # === CLOSING BY HAND A REFUND NOBODY CLAIMS (issue #288, question 3) === #

    def action_btcpay_close_refund(self):
        """Close a review whose money BTCPay returns with a claim link that
        the customer never used. A note is required; the button warns first
        that the link may still pay. Refused while BTCPay reports a payout of
        the refund that is not finished or cancelled."""
        self._btcpay_check_manager()
        for review in self.sudo():
            review._btcpay_lock()
            if review.state != "refunding" or not review.btcpay_refund_pull_payment_id:
                raise UserError(
                    self.env._(
                        "Only a review whose money BTCPay is returning with a claim "
                        "link can be closed by hand. Cancel its refund task instead "
                        "if there is one."
                    )
                )
            note = (review.note or "").strip()
            if not note:
                raise UserError(self.env._("Write a note before closing the review."))
            in_progress = review._btcpay_payouts_in_progress()
            if in_progress:
                raise UserError(
                    self.env._(
                        "BTCPay reports a payout of this refund in progress "
                        "(%(states)s). Wait until it ends or cancel it in BTCPay.",
                        states=", ".join(in_progress),
                    )
                )
            review.btcpay_closed_by_hand = True
            review._btcpay_decided("closed")
            lang = review.transaction_id._btcpay_staff_lang()
            review.message_post(
                body=review.with_context(lang=lang).env._(
                    "Closed by hand while the claim link was still unpaid: %(note)s",
                    note=note,
                )
            )
        return True

    def _btcpay_paid_after_close(self):
        """The claim link paid after the review was closed by hand: say so,
        once, to the review responsible."""
        self.ensure_one()
        user = self.provider_id.btcpay_review_user_id or self.env.ref(
            "base.user_admin", raise_if_not_found=False
        )
        lang = (user and user.lang) or self.transaction_id._btcpay_staff_lang()
        summary = self.with_context(lang=lang).env._(
            "BTCPay paid the refund %(reference)s after the review was closed by hand",
            reference=self.name,
        )
        if self.activity_ids.filtered(lambda a, s=summary: a.summary == s):
            return
        self.message_post(body=summary)
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=summary,
            user_id=(user or self.env.user).id,
        )

    # === TASKS (R88) === #

    def _btcpay_task_done(self):
        self.filtered(lambda r: r.state == "refunding").write({"state": "closed"})

    def _btcpay_task_cancelled(self):
        self.filtered(lambda r: r.state == "refunding").write({"state": "open"})
