# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common values of spec section E.3 (specs/payment_crypto_treasury.md) on top
of the ledger's common data (R91, D.4).

The providers have no glue module (M6 and M7 come later): a test glue replaces
``payment.transaction._crypto_receipt_lines`` and answers, per provider
reference, the lines of R40 that the fake processor reports. No test opens a
connection. All names, amounts and references are fictional.

How Community books a provider's payment can depend on other installed modules
(see contract_payment_token_demo_test, issue #199): the providers' payment
method lines here name the outstanding receipts account 1109.01 explicitly, so
every payment is booked on it whatever else is installed.
"""

from contextlib import contextmanager
from datetime import datetime

from freezegun import freeze_time

from odoo import Command

from odoo.addons.account_crypto_ledger.tests.common import CryptoLedgerCommon


class CryptoReceiptCommon(CryptoLedgerCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["payment_crypto_receipt"], ["es_DO"], overwrite=True
        )
        cls.payment_method = cls.env.ref("payment.payment_method_unknown")
        cls.btcpay = cls.make_provider("BTCPay Ejemplo", "BTCPay", "BTCP")
        cls.binance = cls.make_provider("Binance Pay Ejemplo", "Binance Pay", "BNPY")
        cls.p_btc_ln = cls.env["account.crypto.place"].create(
            {
                "name": "BTCPay – Lightning",
                "coin_id": cls.btc.id,
                "kind": "own_wallet",
                "network": "lightning",
                "account_id": cls.acc_btc_wallet.id,
            }
        )
        cls.map_place(cls.btcpay, cls.btc, "bitcoin", cls.p_btc_w)
        cls.map_place(cls.btcpay, cls.btc, "lightning", cls.p_btc_ln)
        cls.map_place(cls.btcpay, cls.xmr, "monero", cls.p_xmr_w)
        cls.map_place(cls.binance, cls.usdt, "internal", cls.p_usdt_b)

    def setUp(self):
        super().setUp()
        # what the fake processor reports, per provider reference
        self.fake_lines = {}
        self.glue_calls = []
        test = self

        def fake_receipt_lines(tx):
            tx.ensure_one()
            test.glue_calls.append(tx.provider_reference)
            answer = test.fake_lines.get(tx.provider_reference, [])
            if isinstance(answer, Exception):
                raise answer
            return [dict(line, refs=dict(line["refs"])) for line in answer]

        self.default_receipt_lines = type(
            self.env["payment.transaction"]
        )._crypto_receipt_lines
        self.patch(
            type(self.env["payment.transaction"]),
            "_crypto_receipt_lines",
            fake_receipt_lines,
        )

    # ------------------------------------------------------------------
    @classmethod
    def make_provider(cls, name, journal_name, code, company=None):
        company = company or cls.company
        journal = cls.env["account.journal"].create(
            {
                "name": journal_name,
                "code": code,
                "type": "bank",
                "company_id": company.id,
            }
        )
        provider = (
            cls.env["payment.provider"]
            .sudo()
            .create(
                {
                    "name": name,
                    "code": "none",
                    "state": "disabled",
                    "company_id": company.id,
                }
            )
        )
        receipts = company._crypto_outstanding_accounts()[0]
        cls.env["account.payment.method.line"].create(
            {
                "name": name,
                "payment_method_id": cls.env.ref(
                    "account.account_payment_method_manual_in"
                ).id,
                "journal_id": journal.id,
                "payment_provider_id": provider.id,
                "payment_account_id": receipts.id,
            }
        )
        provider.state = "test"
        assert provider.journal_id == journal
        return provider

    @classmethod
    def map_place(cls, provider, coin, network, place):
        return cls.env["payment.provider.crypto.place"].create(
            {
                "provider_id": provider.id,
                "coin_id": coin.id,
                "network": network,
                "place_id": place.id,
            }
        )

    @staticmethod
    def epoch(seconds):
        """A naive UTC datetime from Unix seconds, as processors report."""
        return datetime.utcfromtimestamp(seconds)

    def line(
        self,
        coin,
        network,
        quantity,
        price,
        when,
        fee="0",
        surcharge="0",
        refs=None,
        final=True,
        price_time=None,
    ):
        """One line of the contract of R40."""
        received = self.utc(when) if isinstance(when, str) else when
        return {
            "coin": coin,
            "network": network,
            "quantity": quantity,
            "price": price,
            "price_time": price_time or received,
            "received_time": received,
            "processor_fee_quantity": fee,
            "surcharge_quantity": surcharge,
            "place_key": f"{coin}:{network}",
            "refs": refs or {},
            "final": final,
        }

    def transaction(
        self,
        provider,
        document,
        provider_reference,
        amount=None,
        operation="online_redirect",
        reference=None,
    ):
        """A transaction for a customer invoice (or, with operation
        ``refund``, a credit note), as the provider module creates it."""
        amount = document.amount_residual if amount is None else amount
        if operation == "refund":
            amount = -abs(amount)
        return (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": self.payment_method.id,
                    "reference": reference or f"{document.name}-{provider_reference}",
                    "amount": amount,
                    "currency_id": document.currency_id.id,
                    "partner_id": document.partner_id.id,
                    "invoice_ids": [Command.set(document.ids)],
                    "provider_reference": provider_reference,
                    "operation": operation,
                }
            )
        )

    def settle(self, tx, when):
        """The provider reports the transaction done; Community's
        post-processing runs (payment, reconciliation) and M2's after it."""
        with freeze_time(when):
            tx._set_done()
            tx._post_process()
        return tx

    @contextmanager
    def frozen(self, when):
        with freeze_time(when):
            yield

    def crypto_moves(self):
        """Journal entries of the crypto journal (CRIP)."""
        return self.env["account.move"].search(
            [("journal_id.code", "=", "CRIP"), ("company_id", "=", self.company.id)]
        )

    def outstanding_line(self, payment):
        return payment.move_id.line_ids.filtered(
            lambda line: line.account_id == payment.outstanding_account_id
        )

    def w1_invoice(self, amount=100.00, date="2027-01-10"):
        return self.invoice("out_invoice", self.customer, amount, date)
