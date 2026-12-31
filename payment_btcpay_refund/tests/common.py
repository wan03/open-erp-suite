# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Common data of the spec's section 15.7, on top of M1's section 15.1.

T1 is a done Bitcoin transaction for F1, T2 a done Monero transaction for F4
(0.1 XMR paid). The fake BTCPay of M1 learns BTCPay's refund call
(``POST …/invoices/{id}/refund``), which answers pull payments PP1, PP2…
Names, keys, addresses and amounts are fictional or the published examples
the spec cites.
"""

import html
import json
from types import SimpleNamespace
from unittest.mock import patch

import requests

from odoo.addons.payment_btcpay_coins.tests.common import (
    HOST,
    NOW_TS,
    STORE,
    BTCPayCoinsHttpCommon,
    FakeBTCPay,
    FakeResponse,
)

LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpayserver.models.payment_transaction",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment_btcpay_refund.models.payment_transaction",
    "odoo.addons.payment_btcpay_refund.models.payment_btcpay_review",
    "odoo.addons.payment_btcpay_refund.controllers.main",
    "odoo.addons.payment.models.payment_transaction",
)
MONERO_ADDRESS = (
    "4AdUndXHHZ6cfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY"
    "45DJ852K5Jv2684Rge"
)
MONERO_INTEGRATED = (
    "4LL9oSLmtpccfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY"
    "45DJ852K5Jv2bYXZKKQePHES9khPK"
)
TRON_ADDRESS = "TNPeeaaFB7K9cmo4uQpcU32zGK8G1NYqeL"
EVM_ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"


def plain(text):
    return html.unescape(str(text or "")).replace("\xa0", " ")


class RefundFakeBTCPay(FakeBTCPay):
    """M1's fake BTCPay, which also creates refunds (pull payments)."""

    def __init__(self):
        super().__init__()
        self.pull_payments = 0

    def save(self):
        state = super().save()
        state["pull_payments"] = self.pull_payments
        return state

    def _invoice_route(self, method, rest, body):
        if len(rest) == 2 and rest[1] == "refund" and method == "POST":
            if rest[0] not in self.invoices:
                return FakeResponse(404, {"code": "invoice-not-found", "message": "No"})
            self.pull_payments += 1
            pp = f"PP{self.pull_payments}"
            return FakeResponse(
                200,
                {
                    "id": pp,
                    "name": f"Refund {rest[0]}",
                    "viewLink": f"{HOST}/pull-payments/{pp}",
                    "amount": "0",
                    "currency": "BTC",
                },
            )
        return super()._invoice_route(method, rest, body)

    def refund_calls(self):
        return [
            c
            for c in self.calls
            if c["method"] == "POST" and c["url"].endswith("/refund")
        ]


class BTCPayRefundCommon(BTCPayCoinsHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = RefundFakeBTCPay()
        cls.startClassPatcher(
            patch(
                "odoo.addons.payment_btcpayserver.models.libs.greenfield_client"
                ".requests",
                SimpleNamespace(
                    request=cls.fake.request, exceptions=requests.exceptions
                ),
            )
        )
        cls.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_refund"], ["es_DO"], overwrite=True
        )
        # Choices as in 15.1: refunds of accepted payments return the
        # document amount (BTCPay variant Fiat, R73).
        cls.b1.btcpay_refund_variant = "Fiat"
        # Staff work in Spanish, as the web client's context says.
        cls.env = cls.env(context=dict(cls.env.context, lang="es_DO"))

    # === payments === #

    def done_tx(self, invoice, coin, method, paid):
        """A transaction for ``invoice`` paid with ``coin``, settled by BTCPay
        and post-processed (an account.payment exists)."""
        tx = self.pay(invoice, coin)
        self.settle(tx, method=method, paid=paid)
        self.assertEqual(tx.state, "done")
        tx._post_process()
        self.env.invalidate_all()
        self.assertTrue(tx.payment_id)
        return tx

    def t1(self):
        return self.done_tx(self.f1, self.coin_btc, "BTC-CHAIN", "0.00040000")

    def t2(self):
        return self.done_tx(self.f4, self.coin_xmr, "XMR-CHAIN", "0.10000000")

    def underpaid(self, coin=None, method="BTC-CHAIN", paid="0.00025", value="1475.00"):
        """An incomplete payment of F1: its BTCPay invoice expired partly
        paid, and a review `underpaid` was opened (M1's test 25)."""
        tx = self.pay(self.f1, coin or self.coin_btc)
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: paid}
        self.fake.set_invoice(
            invoice_id,
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount=value,
        )
        self.W("InvoiceExpired", invoice_id)
        review = self.reviews(tx)
        self.assertEqual(review.kind, "underpaid")
        return tx, review

    def refund_wizard(self, tx, amount=None, user=None):
        Wizard = self.env["payment.refund.wizard"]
        if user:
            Wizard = Wizard.with_user(user)
        wizard = Wizard.with_context(
            active_model="account.payment", active_id=tx.payment_id.id
        ).create({})
        if amount is not None:
            wizard.amount_to_refund = amount
        return wizard

    def refund(self, tx, amount=None, user=None):
        """Community's refund action on the payment of ``tx``, as a billing
        administrator by default."""
        self.refund_wizard(tx, amount, user or self.acc).action_refund()
        self.env.invalidate_all()
        return self.refunds(tx)

    def refunds(self, tx):
        return self.env["payment.transaction"].search(
            [("source_transaction_id", "=", tx.id), ("operation", "=", "refund")],
            order="id",
        )

    def tasks(self, tx=None):
        domain = [("source_transaction_id", "=", tx.id)] if tx else []
        return self.env["payment.btcpay.refund.task"].search(domain, order="id")

    # === webhooks === #

    def payout_webhook(
        self, pull_payment, state, delivery=None, event="PayoutUpdated", payout=None
    ):
        """A signed payout webhook of BTCPay for ``pull_payment``."""
        if delivery is None:
            self._deliveries = getattr(self, "_deliveries", 0) + 1
            delivery = f"P{self._deliveries}"
        body = json.dumps(
            {
                "deliveryId": delivery,
                "webhookId": "WH1",
                "originalDeliveryId": delivery,
                "isRedelivery": False,
                "type": event,
                "timestamp": NOW_TS,
                "storeId": STORE,
                "payoutId": payout or f"PO-{pull_payment}",
                "pullPaymentId": pull_payment,
                "payoutState": state,
            },
            separators=(",", ":"),
        ).encode()
        response = self.post_webhook(body)
        self.assertEqual(response.status_code, 200, response.text[:300])
        return response

    # === mail === #

    def mails_to(self, partner, subject):
        return (
            self.env["mail.mail"].search(
                [("recipient_ids", "in", partner.ids), ("subject", "ilike", subject)]
            )
            | self.env["mail.message"]
            .search([("partner_ids", "in", partner.ids), ("subject", "ilike", subject)])
            .mail_ids
        )

    def mail_bodies(self, partner, subject):
        mails = self.env["mail.mail"].search(
            [("recipient_ids", "in", partner.ids), ("subject", "ilike", subject)]
        )
        return [plain(m.body_html) for m in mails]

    # === manual tasks === #

    def bare_tx(self, coin, partner=None, amount=1180.0, **values):
        """A done BTCPay transaction of ``coin`` with no document, for tasks
        built directly."""
        tx = (
            self.env["payment.transaction"]
            .with_context(btcpay_skip_offer_check=True)
            .create(
                {
                    "provider_id": self.b1.id,
                    "payment_method_id": coin.id,
                    "partner_id": (partner or self.p1).id,
                    "amount": amount,
                    "currency_id": self.dop.id,
                    "reference": f"BARE-{coin.code}-{self._next_bare()}",
                    **values,
                }
            )
        )
        tx._set_done()
        return tx

    def _next_bare(self):
        self._bare = getattr(self, "_bare", 0) + 1
        return self._bare

    def new_task(self, coin, **values):
        tx = values.pop("source", None) or self.bare_tx(coin)
        return (
            self.env["payment.btcpay.refund.task"]
            .sudo()
            .create(
                {
                    "company_id": self.c1.id,
                    "payment_method_id": coin.id,
                    "partner_id": tx.partner_id.id,
                    "source_transaction_id": tx.id,
                    "currency_id": tx.currency_id.id,
                    "amount": tx.amount,
                    "basis": "document_amount",
                    **values,
                }
            )
            .sudo(False)
        )
