# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/contract_recurring_revenue.md, acceptance tests 10-23,
with the provider "Demo" (`payment_demo`) and the token T-ok of contract CA.

All names, RNCs and emails are fictional (RNCs in the 199... range). Charges use
Community's demo provider only; no test reaches the network.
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
        cls.t_ok = cls._token(cls.alfa, "4242", "done")
        cls.ca.payment_token_id = cls.t_ok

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
