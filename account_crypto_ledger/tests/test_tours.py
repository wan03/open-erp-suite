# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Journeys of specs/payment_crypto_treasury.md for M1 (Tours A and B), in
a browser with Spanish active (standards/testing.md)."""

from odoo.tests import HttpCase, tagged

from .common import CryptoLedgerCommon


@tagged("post_install", "-at_install")
class TestTours(CryptoLedgerCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "web", "account"], ["es_DO"], overwrite=False
        )
        (cls.carla | cls.dario).write({"lang": "es_DO"})

    def test_tour_a_policy(self):
        """Tour A (R11-R13): Dario Contador picks every option, sees each
        option's source, and confirms the policy."""
        policy = self.make_policy(confirm=False)
        choices = [
            "cost_method",
            "lot_pooling",
            "measurement",
            "tax_gain_timing",
            "tax_gain_class",
            "long_term_days",
            "closing_price_source",
            "cutoff_time",
        ]
        policy.write(dict.fromkeys(choices, False))
        self.assertFalse(policy.can_confirm)
        self.start_tour(
            "/odoo/action-account_crypto_ledger.account_crypto_policy_action/"
            f"{policy.id}",
            "account_crypto_ledger_policy_tour",
            login="dario_contador",
        )
        self.assertEqual(policy.state, "confirmed")
        self.assertEqual(policy.cost_method_chosen_by, self.dario)
        self.assertEqual(policy.tax_gain_timing, "on_money")
        self.assertIn("DGII", policy.tax_gain_timing_source)

    def test_tour_b_pay_bill(self):
        """Tour B (R36, W7): Carla Gestora pays FACP/2027/00001 with 200 USDT
        from Binance Pay; the preview shows W7's entry and the bill is paid."""
        self.make_policy()
        self.receipt(self.p_usdt_b, "247.500000", 15097.50, "2027-01-15 14:00:00")
        bill = self.invoice("in_invoice", self.supplier, 200.00, "2027-02-01")
        # The wizard proposes "now"; the tour runs on W7's payment time.
        self.patch(
            type(self.env["account.crypto.pay.wizard"]),
            "_crypto_default_time",
            lambda wizard: self.utc("2027-02-10 15:00:00"),
        )
        self.start_tour(
            f"/odoo/action-account.action_move_in_invoice_type/{bill.id}",
            "account_crypto_ledger_pay_tour",
            login="carla_gestora",
        )
        self.assertEqual(bill.payment_state, "paid")
        movements = self.Movement.search([("kind", "=", "supplier_payment")])
        self.assertEqual(movements.place_id, self.p_usdt_b)
        self.assertEqual(movements.quantity_atomic, str(-200 * 10**6))  # 200 USDT
        self.assertLedgerAgrees()
