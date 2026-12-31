# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Journey of specs/payment_crypto_treasury.md for M5 (Tour D), in a
browser with Spanish active (standards/testing.md)."""

from odoo.tests import HttpCase, tagged

from .common import CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestTours(CryptoReconcileCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "web", "mail", "account", "account_crypto_ledger"],
            ["es_DO"],
            overwrite=False,
        )
        cls.carla.write({"lang": "es_DO"})

    def test_tour_d_statement(self):
        """Tour D (R80-R86): Carla Gestora imports test 38's file, confirms
        the suggested line, explains the differing one and marks the
        statement "Conciliado"."""
        mov_a = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-15 14:00:00", {"payment": "PAGO-0001"}
        )
        mov_b = self.movement(self.p_btc_w, "0.00100000", "2027-01-17 20:00:00")
        mov_c = self.movement(
            self.p_btc_w, "0.00050000", "2027-01-20 12:00:00", {"payment": "PAGO-0003"}
        )
        statement = self.statement()
        # Build the Spanish translations of the web client before the browser
        # asks for them: on a slow machine the first build holds the test
        # cursor long enough for the browser's other requests to time out.
        Http = self.env["ir.http"]
        Http._get_web_translations_hash(
            Http._get_web_translations_modules(), "es_DO"
        )
        self.start_tour(
            "/odoo/action-account_crypto_reconcile.account_crypto_statement_action/"
            f"{statement.id}",
            "account_crypto_reconcile_statement_tour",
            login="carla_gestora",
        )
        self.assertEqual(statement.state, "done")
        self.assertEqual(len(statement.line_ids), 3)
        self.assertEqual(
            sorted(statement.line_ids.mapped("match_state")),
            ["explained", "matched", "matched"],
        )
        self.assertEqual(
            self.line(statement, "PAGO-0003").note, "Un satoshi de más en el archivo"
        )
        self.assertEqual(
            (mov_a | mov_b | mov_c).mapped("reconcile_state"),
            ["reconciled", "reconciled", "none"],
        )
