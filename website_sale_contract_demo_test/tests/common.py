# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared set-up of specs/contract_recurring_revenue.md, acceptance tests 30-37,
with the payment providers of the tests: "Demo" (`payment_demo`), published on
the shop, and Community's wire transfer (`payment_custom`) where a test asks for
it. No test reaches the network.

All names, RNCs and emails are fictional (RNCs in the 199... range).
"""

from odoo import Command

from odoo.addons.contract_payment_token_demo_test.tests.common import (
    ContractChargeDemoCommon,
)
from odoo.addons.website_sale_contract.tests.common import ShopContractCommon


class ShopContractDemoCommon(ShopContractCommon, ContractChargeDemoCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.demo_method = cls.env.ref("payment_demo.payment_method_demo")
        # The Demo provider is published.
        cls.provider.write(
            {
                "is_published": True,
                "payment_method_ids": [Command.set(cls.demo_method.ids)],
            }
        )

    @classmethod
    def _wire_transfer_provider(cls):
        """Community's wire transfer (`payment_custom`) for Nube Caribe SRL: no
        tokenization, no gateway."""
        provider = (
            cls.env.ref("payment.payment_provider_transfer")
            .sudo()
            .copy({"company_id": cls.company.id})
        )
        provider.write(
            {
                "name": "Wire Transfer",
                "state": "enabled",
                "is_published": True,
                "journal_id": cls.bank_journal.id,
                "payment_method_ids": [
                    Command.set(
                        cls.env.ref("payment_custom.payment_method_wire_transfer").ids
                    )
                ],
            }
        )
        provider._transfer_ensure_pending_msg_is_set()
        # Community creates no payment method line for `payment_custom`
        # providers; the confirmed transfer's payment needs one on the bank
        # journal (`payment.transaction._create_payment`).
        cls.env["account.payment.method.line"].create(
            {
                "name": "Wire Transfer",
                "journal_id": cls.bank_journal.id,
                "payment_method_id": cls.env.ref(
                    "account.account_payment_method_manual_in"
                ).id,
                "payment_provider_id": provider.id,
            }
        )
        return provider

    def pay(self, order, provider=None, details="4242", state="done", token=None):
        """Pay the order as the shop's payment step does: a transaction for the
        order's total, saving the payment method when `_is_tokenization_required`
        says so (`payment` portal `_create_transaction`), then the provider's
        answer and Community's post-processing."""
        provider = (provider or self.provider).sudo()
        method = token.payment_method_id if token else provider.payment_method_ids[:1]
        tx = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": method.id,
                    "amount": order.amount_total,
                    "currency_id": order.currency_id.id,
                    "partner_id": order.partner_invoice_id.id,
                    "sale_order_ids": [Command.set(order.ids)],
                    "operation": "online_token" if token else "online_direct",
                    "token_id": token.id if token else False,
                    "tokenize": bool(
                        not token
                        and provider.allow_tokenization
                        and provider._is_tokenization_required(sale_order_id=order.id)
                    ),
                }
            )
        )
        if token:
            tx._charge_with_token()
        elif provider.code == "demo":
            tx._process(
                "demo",
                {
                    "reference": tx.reference,
                    "payment_details": details,
                    "simulated_state": state,
                },
            )
        else:
            tx._set_pending()
        tx._post_process()
        return tx

    def contract_invoice(self, contract):
        invoices = contract._get_related_invoices()
        self.assertEqual(len(invoices), 1, "the contract should have one invoice")
        return invoices

    def order_messages(self, order):
        return " ".join(str(m.body) for m in order.message_ids if m.body)
