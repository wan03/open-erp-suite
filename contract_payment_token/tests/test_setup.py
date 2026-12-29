# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 15, 16 and 22 of specs/contract_recurring_revenue.md, and the
set-up, email and access requirements (R18-R22, R34, R38, R49, R50)."""

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import ATTEMPT, ContractChargeCommon


@tagged("post_install", "-at_install")
class TestChargeSetup(ContractChargeCommon):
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

    def test_20_token_usable_conditions(self):
        """Test 16 (R20): tokens that break a condition are refused with the
        condition named; a token of a contact of the customer is accepted."""
        t_beta = self._token(self.beta, "1111", "done")
        t_archived = self._token(self.alfa, "2222", "done")
        t_archived.active = False
        manual = self._demo_provider(
            self.company, self.bank_journal, capture_manually=False
        ).copy({"name": "Demo manual"})
        manual.write({"state": "test", "capture_manually": True})
        t_manual = self._token(self.alfa, "3333", "done", provider=manual)
        other = self.setup_other_company(name="Otra Empresa SRL", vat="199000072")[
            "company"
        ]
        other_provider = (
            self.env["payment.provider"]
            .sudo()
            .search([("code", "=", "demo"), ("company_id", "=", other.id)], limit=1)
        )
        other_provider.write({"state": "test", "allow_tokenization": True})
        t_other = self._token(self.alfa, "6666", "done", provider=other_provider)
        cases = (
            (t_beta, "customer"),
            (t_archived, "archived"),
            (t_manual, "manual"),
            (t_other, "company"),
        )
        for token, word in cases:
            with self.subTest(word=word):
                with self.assertRaisesRegex(ValidationError, word):
                    with self.env.cr.savepoint():
                        self.ca.payment_token_id = token
                self.assertEqual(self.ca.payment_token_id, self.t_ok)
        t_pedro = self._token(self.pedro, "7777", "done")
        self.ca.payment_token_id = t_pedro
        self.assertEqual(self.ca.payment_token_id, t_pedro)

    def test_20b_billing_user_chooses_token(self):
        """R49: billing users choose a contract's payment method."""
        t_pedro = self._token(self.pedro, "7777", "done")
        action = self.ca.with_user(self.laura).action_charge_set_token()
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.laura)
            .with_context(**action["context"])
            .create({"payment_token_id": t_pedro.id})
        )
        wizard.action_confirm()
        self.assertEqual(self.ca.payment_token_id, t_pedro)
        t_beta = self._token(self.beta, "1111", "done")
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.laura)
            .with_context(**action["context"])
            .create({"payment_token_id": t_beta.id})
        )
        with self.assertRaises(ValidationError):
            wizard.action_confirm()

    def test_21_linked_records(self):
        """R21: the token's dialog lists the contracts that use it."""
        info = self.t_ok.get_linked_records_info()
        self.assertEqual(len(info), 1)
        self.assertEqual(info[0]["id"], self.ca.id)
        self.assertEqual(info[0]["name"], "CA")
        self.assertTrue(info[0]["url"])

    def test_22_unusable_token_warning(self):
        """R22: an archived token or a disabled provider makes the contract
        show the warning, and the token is not used."""
        self.assertFalse(self.ca.payment_token_unusable)
        self.t_ok.active = False
        self.ca.invalidate_recordset()
        self.assertTrue(self.ca.payment_token_unusable)
        self.t_ok.active = True
        self.provider.state = "disabled"
        self.ca.invalidate_recordset()
        self.assertTrue(self.ca.payment_token_unusable)

    def test_15_removed_token_then_new_token(self):
        """Test 15 (R22, R34, R37): no usable payment method, one email per
        invoice, then a new token from the portal is charged."""
        self.invoice_job("2026-05-01 06:00:00")
        self.charge_job("2026-05-01 08:00:00")
        may = self.invoices()
        self.assertEqual(may.amount_residual, 0.0)
        # On 2026-05-20 the customer removes T-ok.
        self.t_ok.active = False
        self.ca.invalidate_recordset()
        self.assertTrue(self.ca.payment_token_unusable)
        self.invoice_job("2026-06-01 06:00:00")
        june = self.invoices() - may
        mails = self.charge_job("2026-06-01 08:00:00")
        attempt = self.attempts(invoice=june)
        self.assertEqual(attempt.outcome, "not_attempted")
        self.assertEqual(attempt.reason, "no usable payment method")
        self.assertFalse(attempt.next_retry_date)
        mail = self.mails_to(mails, "compras@alfa.test")
        self.assertEqual(len(mail), 1)
        self.assertIn(f"/my/contracts/{self.ca.id}", str(mail.body_html))
        self.assertIn(june.name, str(mail.body_html))
        # Another run: nothing new, and at most one email per invoice.
        mails = self.charge_job("2026-06-01 09:00:00")
        self.assertEqual(len(self.attempts(invoice=june)), 1)
        self.assertFalse(self.mails_to(mails, "compras@alfa.test"))
        # The customer saves T-new and chooses it on the portal page.
        t_new = self._token(self.alfa, "4444", "done")
        with self.at("2026-06-03 10:00:00"):
            self.ca._portal_set_payment_token(t_new)
        self.assertEqual(self.ca.payment_token_id, t_new)
        self.assertIn("changed the payment method", self.messages())
        self.charge_job("2026-06-03 11:00:00")
        new = self.attempts(invoice=june)[1:]
        self.assertEqual(len(new), 1)
        self.assertEqual(new.origin, "new_token")
        self.assertEqual(new.attempt_number, 2)
        self.assertEqual(new.outcome, "paid")
        self.assertEqual(june.amount_residual, 0.0)

    def test_38_templates_in_spanish(self):
        """R38: the three templates exist in English and Spanish."""
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"]._load_module_terms(
            ["contract_payment_token"], ["es_ES"], overwrite=True
        )
        self.alfa.lang = "es_ES"
        self.t_ok.demo_simulated_state = "error"
        self.invoice_job("2026-05-01 06:00:00")
        mails = self.charge_job("2026-05-01 08:00:00")
        mail = self.mails_to(mails, "compras@alfa.test")
        self.assertEqual(len(mail), 1)
        self.assertIn("mayo", str(mail.body_html))
        self.assertIn("rechaz", str(mail.body_html))
        for xmlid in (
            "mail_template_charge_retry",
            "mail_template_charge_pay",
            "mail_template_charge_add_method",
        ):
            template = self.env.ref(f"contract_payment_token.{xmlid}")
            self.assertEqual(template.model, "account.move")
            english = template.with_context(lang="en_US").body_html
            spanish = template.with_context(lang="es_ES").body_html
            self.assertNotEqual(english, spanish, xmlid)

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
