# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Browser journeys of M6 (standards/testing.md), with Spanish active: the
read-only key on the provider (R49), and the journey of the issue: an invoice
paid in BTC through BTCPay, the receipt in the ledger to the cent, and the
same payment reconciled with what BTCPay reports (tests 17 and 37)."""

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import INVOICE_17, PAYMENT_17, READ_KEY, BTCPayReceiptCommon


@tagged("post_install", "-at_install")
class TestTours(BTCPayReceiptCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            [
                "base",
                "web",
                "mail",
                "account",
                "payment",
                "account_payment",
                "account_crypto_ledger",
                "account_crypto_reconcile",
                "payment_crypto_receipt",
            ],
            ["es_DO"],
            overwrite=False,
        )
        cls.ana = new_test_user(
            cls.env,
            login="ana_admin",
            name="Ana Admin",
            groups="base.group_user,base.group_system,account.group_account_manager,"
            "account_crypto_ledger.group_crypto_manager",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz="America/Santo_Domingo",
        )
        (cls.carla | cls.ana).write({"lang": "es_DO"})

    def warm_translations(self):
        """Build the Spanish translations of the web client before the
        browser asks for them (a slow first build can time out the
        browser's other requests)."""
        Http = self.env["ir.http"]
        Http._get_web_translations_hash(Http._get_web_translations_modules(), "es_DO")

    def test_tour_read_only_key(self):
        """R49: Ana Admin opens the BTCPay provider, reads on the tab
        "Criptoactivos" that the key needs only the two read permissions, and
        sets the read-only key."""
        self.warm_translations()
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.btcpay.id}",
            "payment_btcpayserver_crypto_receipt_key_tour",
            login="ana_admin",
        )
        self.assertEqual(self.btcpay.sudo().btcpay_crypto_api_key, READ_KEY)

    def test_tour_paid_and_reconciled(self):
        """Tests 17 and 37 as one journey: the customer pays FAC/2027/00001
        (USD 100.00) in BTC through BTCPay; the receipt is in the ledger to
        the cent (1105.01 Dr 6,100.00); Carla Gestora opens a BTCPay
        statement of P-BTC-W for January, gets the rows from BTCPay, sees
        the payment and its wallet line reconciled and the balances equal,
        and marks the statement "Conciliado"."""
        self.invoice_17()
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        movement = tx.crypto_movement_ids
        self.assertEntry(
            movement.move_id,
            [("1105.01", 6100.00, 0.0, None), ("1109.01", 0.0, 6100.00, -100.00)],
        )
        txid = movement.external_refs["txid"]
        self.server.wallet_transactions = [
            {
                "transactionHash": txid,
                "comment": "",
                "amount": "0.00200000",
                "blockHash": "b" * 64,
                "blockHeight": 900001,
                "confirmations": 6,
                "timestamp": 1800021900,
                "status": "Confirmed",
                "labels": {},
            }
        ]
        self.server.confirmed_balance = "0.00200000"
        statement = self.Statement.create(
            {
                "place_id": self.p_btc_w.id,
                "source": "btcpay",
                "date_from": self.utc("2027-01-01 00:00:00"),
                "date_to": self.utc("2027-01-31 23:59:59"),
            }
        )
        self.warm_translations()
        self.start_tour(
            "/odoo/action-account_crypto_reconcile.account_crypto_statement_action/"
            f"{statement.id}",
            "payment_btcpayserver_crypto_receipt_journey_tour",
            login="carla_gestora",
        )
        self.assertEqual(statement.state, "done")
        self.assertEqual(
            sorted(statement.line_ids.mapped("reference")), sorted([PAYMENT_17, txid])
        )
        self.assertEqual(set(statement.line_ids.mapped("match_state")), {"matched"})
        self.assertEqual(statement.line_ids.movement_id, movement)
        self.assertEqual(movement.reconcile_state, "reconciled")
