# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Tour C of specs/payment_crypto_treasury.md (R52, R54, R62, R64), in a
browser with Spanish active (standards/testing.md)."""

from odoo.tests import HttpCase, tagged

from .common import CryptoConversionCommon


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
            "/odoo/action-account_crypto_conversion.account_crypto_exchange_account_action/new",
            "account_crypto_conversion_account_tour",
            login="ana_admin",
        )
        account = Account.search([("name", "=", "Simulador Tour")])
        self.assertEqual(len(account), 1)
        self.assertTrue(account.access_passed)
        self.assertEqual(account.limit_max_day, 80000.00)
        self.start_tour(
            "/odoo/action-account_crypto_conversion.account_crypto_conversion_rule_action/new",
            "account_crypto_conversion_rule_tour",
            login="ana_admin",
        )
        rule = (
            self.env["account.crypto.conversion.rule"]
            .with_context(active_test=False)
            .search(
                [("exchange_account_id", "=", account.id)]
            )
        )
        self.assertEqual(rule.target_currency_id, self.usd)
        self.assertFalse(rule.active, "its activation waits for approval")
        self.start_tour(
            "/odoo/action-account_crypto_conversion.account_crypto_exchange_account_action/"
            f"{account.id}",
            "account_crypto_conversion_dry_run_tour",
            login="ana_admin",
        )
        self.assertTrue(account.dry_run)
        request = self.env["account.crypto.change.request"].search(
            [("res_model", "=", account._name), ("res_id", "=", account.id)]
        )
        self.assertEqual(request.requester_id, self.ana)
        self.start_tour(
            "/odoo/action-account_crypto_conversion.account_crypto_change_request_action",
            "account_crypto_conversion_approve_tour",
            login="beto_admin",
        )
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.beto)
        self.assertFalse(account.dry_run)
