# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journeys of the screens M2 adds (R41, R48, R39), with Spanish
active (standards/testing.md)."""

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import CryptoReceiptCommon

TX_DONE = "2027-01-15 14:00:00"
REF = "BTCPAY-INV-0001"


@tagged("post_install", "-at_install")
class TestTours(CryptoReceiptCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "web", "mail", "account", "payment", "account_payment"],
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

    def pending_tx(self):
        self.make_policy()
        self.btcpay.crypto_place_ids.filtered(
            lambda row: row.place_key == "BTC:bitcoin"
        ).unlink()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00200000",
                "50000.00",
                self.epoch(1800021600),
                refs={"invoice": REF, "payment": "aaaa01-0"},
            )
        ]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertTrue(tx.crypto_pending)
        return tx

    def test_tour_provider_places(self):
        """R41: Ana Admin opens the provider, goes to the tab "Criptoactivos"
        and maps BTC on the bitcoin network to "Billetera BTCPay – BTC"."""
        self.btcpay.crypto_place_ids.filtered(
            lambda row: row.place_key == "BTC:bitcoin"
        ).unlink()
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.btcpay.id}",
            "payment_crypto_receipt_provider_tour",
            login="ana_admin",
        )
        self.assertEqual(self.btcpay._crypto_place_for("BTC:bitcoin"), self.p_btc_w)

    def test_tour_retry(self):
        """R39, R48: Carla Gestora opens a pending transaction, reads the
        reason, presses "Reintentar" once the place exists, and sees the
        receipt in the section "Criptoactivos"."""
        tx = self.pending_tx()
        self.map_place(self.btcpay, self.btc, "bitcoin", self.p_btc_w)
        self.start_tour(
            f"/odoo/action-payment.action_payment_transaction/{tx.id}",
            "payment_crypto_receipt_retry_tour",
            login="carla_gestora",
        )
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(len(tx.crypto_movement_ids), 1)
        self.assertLedgerAgrees()

    def test_tour_payment_button(self):
        """R48: from Community's payment, the smart button "Movimientos de
        criptoactivos" opens the receipt."""
        tx = self.pending_tx()
        self.map_place(self.btcpay, self.btc, "bitcoin", self.p_btc_w)
        tx.action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.start_tour(
            f"/odoo/action-account.action_account_payments/{tx.payment_id.id}",
            "payment_crypto_receipt_payment_tour",
            login="carla_gestora",
        )
