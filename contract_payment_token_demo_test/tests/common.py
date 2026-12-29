# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/contract_recurring_revenue.md, acceptance tests 10-23,
with the provider "Demo" (`payment_demo`) and the token T-ok of contract CA.

All names, RNCs and emails are fictional (RNCs in the 199... range). Charges use
Community's demo provider only; no test reaches the network.

How a charge's payment is booked depends on the database, not on this module
(issue #199):

- the bank journal's payment method lines: Community's `account_payment` names
  the company's Outstanding Receipts account on the line it creates for a
  provider, and other modules may name one on other lines;
- `account.move._get_invoice_in_payment_state()`: Community returns "paid", and
  then books every payment, on the company's Outstanding Receipts account when
  its method line names none. A module that turns on bank reconciliation (OCA's
  `account_payment_batch_oca`, for instance) makes it return "in_payment"; from
  then on a payment is booked only on the outstanding account its method line
  names, and stays "in process", and its invoice "in payment", until a bank
  statement line is matched with it.

So that the tests give the same result whichever modules are installed, the
shared data names no outstanding account on the bank journal's inbound lines,
and every test runs with Community's own booking ("paid"), unless it chooses
another with `_book_payments_as`.
"""

from odoo import Command

from odoo.addons.contract_payment_token.tests.common import ContractChargeCommon


class ContractChargeDemoCommon(ContractChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Banco Demo",
                "code": "BDEMO",
                "type": "bank",
                "company_id": cls.company.id,
            }
        )
        cls.provider = cls._demo_provider(cls.company, cls.bank_journal)
        # Issue #199: the inbound lines of the journal, the provider's among
        # them, name no outstanding account.
        cls.bank_journal.inbound_payment_method_line_ids.payment_account_id = False
        cls.t_ok = cls._token(cls.alfa, "4242", "done")
        cls.ca.payment_token_id = cls.t_ok

    def setUp(self):
        super().setUp()
        self._book_payments_as("paid")

    def _book_payments_as(self, invoice_in_payment_state):
        """Issue #199: choose how payments are booked for the rest of the test,
        whatever the installed modules make of it. "paid" is Community's own
        booking; "in_payment" is the booking of a database with bank
        reconciliation (see the module docstring)."""
        self.patch(
            self.registry["account.move"],
            "_get_invoice_in_payment_state",
            lambda move: invoice_in_payment_state,
        )
        self.assertEqual(
            self.env["account.move"]._get_invoice_in_payment_state(),
            invoice_in_payment_state,
        )

    def _provider_method_line(self):
        """The bank journal's inbound line that the demo provider's payments
        use (`payment.transaction._create_payment`)."""
        line = self.bank_journal.inbound_payment_method_line_ids.filtered(
            lambda method_line: method_line.payment_provider_id == self.provider
        )
        self.assertEqual(len(line), 1)
        return line

    @classmethod
    def _demo_provider(cls, company, journal, **values):
        provider = (
            cls.env["payment.provider"]
            .sudo()
            .search([("code", "=", "demo"), ("company_id", "=", company.id)], limit=1)
        )
        if not provider:
            provider = (
                cls.env.ref("payment.payment_provider_demo")
                .sudo()
                .copy({"company_id": company.id})
            )
        provider.write(
            {
                "state": "test",
                "allow_tokenization": True,
                "capture_manually": False,
                "available_currency_ids": [Command.clear()],
                **values,
            }
        )
        provider.journal_id = journal
        return provider

    @classmethod
    def _token(cls, partner, details, state, provider=None, **values):
        provider = provider or cls.provider
        return (
            cls.env["payment.token"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": cls.env.ref(
                        "payment_demo.payment_method_demo"
                    ).id,
                    "payment_details": details,
                    "partner_id": partner.id,
                    "provider_ref": f"demo-{details}",
                    "demo_simulated_state": state,
                    **values,
                }
            )
        )
