# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journey of M7 (standards/testing.md), with Spanish active: the
journey of the issue for Binance Pay. An invoice is paid in USDT through
Binance Pay (the provider learns it from Binance's order query), the receipt
is in the ledger to the cent, and the same payment is reconciled with what
Binance Pay reports (tests 18 and R88)."""

from odoo.tests import HttpCase, tagged

from odoo.addons.payment_binance_merchant import const

from .common import PREPAY_18, TRADE_NO_18, TX_DONE, BinanceReceiptCommon


@tagged("post_install", "-at_install")
class TestTours(BinanceReceiptCommon, HttpCase):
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
        cls.carla.write({"lang": "es_DO"})

    def test_tour_paid_and_reconciled(self):
        """Test 18 and R88 as one journey: the customer pays FAC/2027/00002
        (USD 250.00) with Binance Pay; the provider processes Binance's
        answer and the transaction is done; the receipt is in the ledger to
        the cent (1105.03 Dr 15,097.50, 6201.02 Dr 152.50); Carla Gestora
        gets the rows of a Binance Pay statement of P-USDT-B, sees the
        payment reconciled, and marks the statement "Conciliado"."""
        order = self.order_18()
        invoice = self.w2_invoice()
        tx = self.binance_tx(invoice, PREPAY_18, "250.00", trade_no=TRADE_NO_18)
        tx.sudo()._set_pending()
        # what the provider module reads from Binance's order query
        facts = {
            "source": "query",
            "status": order["status"],
            "prepay_id": order["prepayId"],
            **tx._binance_payment_facts(order),
        }
        with self.frozen(TX_DONE):
            tx.sudo()._process(const.PROVIDER_CODE, facts)
            self.assertEqual(tx.state, "done")
            tx._post_process()
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        movement = tx.crypto_movement_ids
        self.assertEntry(
            movement.move_id,
            [
                ("1105.03", 15097.50, 0.0, None),
                ("6201.02", 152.50, 0.0, None),
                ("1109.01", 0.0, 15250.00, -250.00),
            ],
        )
        statement = self.Statement.create(
            {
                "place_id": self.p_usdt_b.id,
                "source": "binance_pay",
                "date_from": self.utc("2027-01-01 00:00:00"),
                "date_to": self.utc("2027-01-31 23:59:59"),
            }
        )
        Http = self.env["ir.http"]
        Http._get_web_translations_hash(Http._get_web_translations_modules(), "es_DO")
        self.start_tour(
            "/odoo/action-account_crypto_reconcile.account_crypto_statement_action/"
            f"{statement.id}",
            "payment_binance_merchant_crypto_receipt_journey_tour",
            login="carla_gestora",
        )
        self.assertEqual(statement.state, "done")
        self.assertEqual(statement.line_ids.reference, PREPAY_18)
        self.assertEqual(statement.line_ids.match_state, "matched")
        self.assertEqual(movement.reconcile_state, "reconciled")
