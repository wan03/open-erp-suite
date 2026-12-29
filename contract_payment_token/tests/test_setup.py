# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 22 (settings) of specs/contract_recurring_revenue.md, and the
set-up and access requirements that need no payment provider (R18, R19, R49,
R50). The tests with payment methods are in contract_payment_token_demo_test."""

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.modules.module import get_manifest
from odoo.tests import new_test_user, tagged

from .common import ATTEMPT, ContractChargeCommon


@tagged("post_install", "-at_install")
class TestChargeSetup(ContractChargeCommon):
    def test_00_demo_provider_not_a_dependency(self):
        """Module facts (spec 0.5, issue #191): `payment_demo` is for tests
        only, so installing this module does not install the demo provider."""
        seen = set()
        todo = ["contract_payment_token"]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            todo.extend(get_manifest(name)["depends"])
        self.assertIn("account_payment", seen)
        self.assertNotIn("payment_demo", seen)

    def test_18_settings_defaults_and_ranges(self):
        """Test 22 (R18): defaults, and values outside the ranges are refused
        when the settings are saved."""
        company = self.env["res.company"].create({"name": "Empresa Nueva SRL"})
        self.assertEqual(company.contract_charge_retries, 3)
        self.assertEqual(company.contract_charge_retry_days, 3)
        self.assertEqual(company.contract_charge_stop_days, 0)
        self.assertTrue(company.contract_charge_send_invoice)
        # Community's settings screen also needs the Settings group.
        admin = new_test_user(
            self.env,
            login="admin.cuentas",
            groups="account.group_account_manager,base.group_system",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        settings = self.env["res.config.settings"].with_user(admin)
        for bad in (
            {"contract_charge_retries": 11},
            {"contract_charge_retry_days": 0},
            {"contract_charge_stop_days": 400},
        ):
            with self.subTest(**bad), self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    settings.create(bad).execute()
        settings.create(
            {"contract_charge_retries": 0, "contract_charge_stop_days": 365}
        ).execute()
        self.assertEqual(self.company.contract_charge_retries, 0)
        self.assertEqual(self.company.contract_charge_stop_days, 365)

    def test_19_only_customer_templates(self):
        """R19: the option is on templates and contracts, off by default."""
        template = self.env["contract.template"].create({"name": "Sin cargo"})
        self.assertFalse(template.charge_automatically)
        contract = self._create_contract("CX", self.alfa, template=template)
        self.assertFalse(contract.charge_automatically)

    def test_49_access(self):
        """R49: billing users read attempts; nobody creates, edits or deletes
        them; billing users hold and resume."""
        self.invoice_job("2026-05-01 06:00:00")
        attempt = self.attempts().with_user(self.laura)
        self.assertEqual(attempt.outcome, "queued")
        for user in (self.laura, self.manager):
            model = self.env[ATTEMPT].with_user(user)
            with self.assertRaises(AccessError):
                model.create({"contract_id": self.ca.id, "company_id": self.company.id})
            with self.assertRaises(AccessError):
                attempt.with_user(user).write({"outcome": "paid"})
            with self.assertRaises(AccessError):
                attempt.with_user(user).unlink()
        salesman = new_test_user(
            self.env,
            login="vendedor",
            groups="base.group_user",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        with self.assertRaises(AccessError):
            self.env[ATTEMPT].with_user(salesman).search([])
        with self.assertRaises(AccessError):
            self.ca.with_user(salesman).sudo(False)._charge_check_billing_user()

    def test_50_company_rules(self):
        """R50: users see only attempts of their allowed companies."""
        self.invoice_job("2026-05-01 06:00:00")
        other = self.setup_other_company(name="Otra Empresa SRL", vat="199000072")[
            "company"
        ]
        user = new_test_user(
            self.env,
            login="otra.cobros",
            groups="account.group_account_invoice",
            company_id=other.id,
            company_ids=[Command.set(other.ids)],
        )
        self.assertFalse(self.env[ATTEMPT].with_user(user).search([]))
        self.assertTrue(self.env[ATTEMPT].with_user(self.laura).search([]))
