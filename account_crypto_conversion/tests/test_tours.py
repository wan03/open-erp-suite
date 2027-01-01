# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Tour C of specs/payment_crypto_treasury.md (R52, R54, R62, R64), in a
browser with Spanish active (standards/testing.md)."""

from odoo.tests import HttpCase, tagged

from .common import CryptoConversionCommon

ACTION = "/odoo/action-account_crypto_conversion.account_crypto_%s_action"


@tagged("post_install", "-at_install")
class TestTours(CryptoConversionCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "web", "mail", "account"], ["es_DO"], overwrite=False
        )
        (cls.ana | cls.beto).write({"lang": "es_DO"})
        cls.company.crypto_two_person = True

    freeze_clock = False

    def test_tour_c_exchange_account(self):
        """Tour C (R52, R54, R62, R64): Ana creates an exchange account with
        the simulator, checks its permissions, creates a rule and turns off
        dry run; the change waits; Beto approves it."""
        Account = self.env["account.crypto.exchange.account"]
        self.start_tour(
            ACTION % "exchange_account" + "/new",
            "account_crypto_conversion_account_tour",
            login="ana_admin",
        )
        account = Account.search([("name", "=", "Simulador Tour")])
        self.assertEqual(len(account), 1)
        self.assertTrue(account.access_passed)
        self.assertEqual(account.limit_max_day, 80000.00)
        self.start_tour(
            ACTION % "conversion_rule" + "/new",
            "account_crypto_conversion_rule_tour",
            login="ana_admin",
        )
        rule = (
            self.env["account.crypto.conversion.rule"]
            .with_context(active_test=False)
            .search([("exchange_account_id", "=", account.id)])
        )
        self.assertEqual(rule.target_currency_id, self.usd)
        self.assertFalse(rule.active, "its activation waits for approval")
        self.start_tour(
            ACTION % "exchange_account" + f"/{account.id}",
            "account_crypto_conversion_dry_run_tour",
            login="ana_admin",
        )
        self.assertTrue(account.dry_run)
        request = self.env["account.crypto.change.request"].search(
            [("res_model", "=", account._name), ("res_id", "=", account.id)]
        )
        self.assertEqual(request.requester_id, self.ana)
        self.start_tour(
            ACTION % "change_request",
            "account_crypto_conversion_approve_tour",
            login="beto_admin",
        )
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.beto)
        self.assertFalse(account.dry_run)

    def test_tour_292_key_refused(self):
        """Issue #292, point 1: Ana sees why the exchange account went back
        to dry run, checks the permissions (the refusal is lifted, dry run
        stays on) and turns dry run off; with the two-person rule, Beto
        approves."""
        account = self.account
        account.with_context(crypto_change_apply=True).enabled = True
        account.action_check_access()
        account._crypto_key_refused("auth", "Rechazo de ejemplo (auth)")
        self.assertTrue(account.dry_run)
        self.start_tour(
            ACTION % "exchange_account" + f"/{account.id}",
            "account_crypto_conversion_key_refused_tour",
            login="ana_admin",
        )
        self.assertFalse(account.key_refused_at)
        self.assertTrue(account.access_passed)
        self.assertTrue(account.dry_run, "a person turns it off, with approval")
        request = self.env["account.crypto.change.request"].search(
            [
                ("res_model", "=", account._name),
                ("res_id", "=", account.id),
                ("state", "=", "pending"),
            ]
        )
        self.assertEqual(request.requester_id, self.ana)
        request.with_user(self.beto).action_approve()
        self.assertFalse(account.dry_run)

    def test_tour_292_retry(self):
        """Issue #292, point 2: Ana sees that the exchange refused an order
        and that its queue is held, then retries; the log names her."""
        self.company.with_context(crypto_change_apply=True).write(
            {"crypto_live_conversions": True}
        )
        self.account.with_context(crypto_change_apply=True).enabled = True
        conversion = self.Conversion._crypto_create(
            self.rule, 200000, {"state": "draft"}
        )
        conversion._crypto_finish("failed", "Rechazo de ejemplo (min_size)")
        self.rule._crypto_hold_refused(
            conversion, "min_size", "Rechazo de ejemplo (min_size)"
        )
        self.start_tour(
            ACTION % "conversion_rule" + f"/{self.rule.id}",
            "account_crypto_conversion_retry_tour",
            login="ana_admin",
        )
        self.assertFalse(self.rule.refused_conversion_id)
        row = self.Log.search([("kind", "=", "retry")])
        self.assertIn("Ana Admin", row.summary)
        self.assertIn(conversion.name, row.summary)
