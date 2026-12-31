# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/payment_btcpay_coins.md, section 15.12 (contracts paid
by link, M7), on top of the shared data of `contract_payment_token`.

Contract template CT1 is monthly with "send a payment link with each invoice";
contract K1 is for P1 from CT1, one line DOP 1,000.00 + ITBIS 18 %, next
invoice 2026-12-01. The clock of the spec is 2026-12-01 12:00:00 UTC.

The payment provider is a test double with code "none" (Community's generic
code), so that no test depends on a provider module or on the network.

All names and emails are fictional.
"""

import html
from contextlib import contextmanager
from unittest.mock import patch

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.contract_payment_token.tests.common import (
    ATTEMPT,
    ContractChargeCommon,
)

LANG = "es_DO"
SPEC_NOW = "2026-12-01 12:00:00"


class ContractLinkCommon(ContractChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["contract_payment_token", "contract_payment_link"],
            [LANG],
            overwrite=True,
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "account_payment.enable_portal_payment", True
        )
        cls.p1 = cls.env["res.partner"].create(
            {
                "name": "Ana Pérez",
                "email": "ana@ejemplo.test",
                "lang": LANG,
            }
        )
        cls.u1 = new_test_user(
            cls.env,
            login="ana.portal",
            password="ana.portal",
            name="Ana Pérez",
            email="ana@ejemplo.test",
            groups="base.group_portal",
            partner_id=cls.p1.id,
        )
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Banco",
                "code": "BNCO",
                "type": "bank",
                "company_id": cls.company.id,
            }
        )
        cls.pm = cls.env.ref("payment.payment_method_unknown")
        cls.provider = (
            cls.env["payment.provider"]
            .sudo()
            .create(
                {
                    "name": "Proveedor de prueba",
                    "code": "none",
                    "state": "test",
                    "is_published": True,
                    "company_id": cls.company.id,
                    "allow_tokenization": True,
                    "payment_method_ids": [Command.set(cls.pm.ids)],
                }
            )
        )
        cls.provider.journal_id = cls.bank_journal
        # Activated once a provider uses it (Community's rule).
        cls.pm.write({"active": True, "support_tokenization": True})
        cls.ct1 = cls.env["contract.template"].create(
            {
                "name": "CT1 mensual por enlace",
                "contract_type": "sale",
                "charge_by_link": True,
                "company_id": cls.company.id,
            }
        )
        cls.k1 = cls._create_contract(
            "K1",
            cls.p1,
            template=cls.ct1,
            price=1000.0,
            quantity=1,
            date_start="2026-12-01",
        )
        cls.k1.message_subscribe(partner_ids=cls.p1.ids)

    def setUp(self):
        super().setUp()
        # Issue #199: a module that turns on bank reconciliation (OCA's
        # account_payment_batch_oca, for instance) changes how a registered
        # payment is booked. Tests that pay an invoice by hand use
        # Community's own booking, whichever modules are installed.
        self.patch(
            self.registry["account.move"],
            "_get_invoice_in_payment_state",
            lambda move: "paid",
        )

    # ------------------------------------------------------------------ helpers

    def k1_invoice(self):
        """Test 92: the scheduled invoicing of 2026-12-01 issues K1's invoice."""
        self.invoice_job("2026-12-01 06:00:00")
        invoice = self.invoices(self.k1)
        self.assertEqual(len(invoice), 1)
        return invoice

    def k1_link_sent(self):
        invoice = self.k1_invoice()
        mails = self.charge_job(SPEC_NOW)
        return invoice, mails

    def followup(self, moment):
        with self.at(moment), self.mock_mail_gateway():
            self.env[ATTEMPT]._cron_charge_followup()
        return self._new_mails

    def to_p1(self, mails):
        return self.mails_to(mails, "ana@ejemplo.test")

    def tx(self, invoice, amount=None):
        return (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "amount": amount or invoice.amount_residual,
                    "currency_id": invoice.currency_id.id,
                    "partner_id": invoice.partner_id.id,
                    "invoice_ids": [Command.set(invoice.ids)],
                }
            )
        )

    @staticmethod
    def text(mail):
        return html.unescape(str(mail.body_html or ""))

    @classmethod
    def _dummy_token(cls, partner):
        return (
            cls.env["payment.token"]
            .sudo()
            .create(
                {
                    "provider_id": cls.provider.id,
                    "payment_method_id": cls.pm.id,
                    "payment_details": "4242",
                    "partner_id": partner.id,
                    "provider_ref": "prueba-4242",
                }
            )
        )

    @contextmanager
    def _provider_answers(self, state):
        """The test provider answers a saved-method charge with ``state``
        ("done", "pending" or "error"), as a real provider would."""
        tx_class = type(self.env["payment.transaction"])

        def answer(tx):
            if state == "done":
                tx._set_done()
            elif state == "pending":
                tx._set_pending()
            else:
                tx._set_error("Rechazado por el banco de prueba")

        # Community's post-processing books an account.payment on a payment
        # method line of the provider, which a provider with code "none" does
        # not have; the booking is Community's, not ours.
        with (
            patch.object(tx_class, "_send_payment_request", answer),
            patch.object(tx_class, "_create_payment", lambda tx, **kw: None),
        ):
            yield
