# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixtures of the spec's acceptance tests 35 to 37, all fictional. No call
reaches Binance: step S5 only touches the setup of the provider."""

from odoo import Command
from odoo.tests import TransactionCase

TEMPLATE = "payment_binance_merchant.payment_provider_binance_merchant"
TOPIC = "do_dgii_payment_method"
API_KEY = "PUBKEYFICTICIA0000000000000000001"
SECRET = "k3vq9xw2mzt7rbn4ydh8csj5pfla6ge0uoi1qwertyzxcvbnmasdfghjklpoiuyt"
# R112: the six sources of the Dominican notice (see the data file for how
# they are counted), and a word that identifies each one.
SOURCE_MARKERS = (
    "228",
    "183-02",
    "27 June 2017",
    "JM 210129-02",
    "267",
    "10 October 2023",
)


class DominicanBinanceCommon(TransactionCase):
    """A Dominican company and a US company, each with a chart of accounts (so
    each has a bank journal) and its own Binance Pay provider in test state."""

    # Set by the Spanish tests: load the terms before the providers are made.
    spanish = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.spanish:
            cls.env["res.lang"]._activate_lang("es_DO")
            cls.env["ir.module.module"]._load_module_terms(
                [
                    "base",
                    "account",
                    "payment",
                    "payment_binance_merchant",
                    "l10n_do_dgii_formats",
                    "l10n_do_payment_binance_merchant",
                ],
                ["es_DO"],
                overwrite=True,
            )
        cls.template = cls.env.ref(TEMPLATE)
        cls.company_do, cls.provider_do = cls._company_with_provider(
            "Panadería Ficticia del Caribe", "base.do", "base.DOP", "do"
        )
        cls.company_us, cls.provider_us = cls._company_with_provider(
            "Ficticia Bakery Supplies Inc.", "base.us", "base.USD", "generic_coa"
        )
        cls.journal_do = cls.provider_do.journal_id
        cls.admin = cls.env["res.users"].create(
            {
                "name": "Admin Ficticio",
                "login": "admin_ficticio_s5",
                "email": "admin@example.do",
                "company_id": cls.company_do.id,
                "company_ids": [Command.set((cls.company_do | cls.company_us).ids)],
                "group_ids": [
                    Command.link(cls.env.ref("base.group_system").id),
                    Command.link(cls.env.ref("account.group_account_manager").id),
                ],
            }
        )
        if cls.spanish:
            cls.admin.lang = "es_DO"
        for provider in cls.provider_do | cls.provider_us:
            cls.env["payment.provider.decision"].with_user(cls.admin)._record(
                provider, "binance_eligibility", "confirmed"
            )

    @classmethod
    def _company_with_provider(cls, name, country, currency, chart):
        currency = cls.env.ref(currency)
        currency.active = True
        company = cls.env["res.company"].create(
            {
                "name": name,
                "country_id": cls.env.ref(country).id,
                "currency_id": currency.id,
            }
        )
        cls.env["account.chart.template"].try_loading(
            chart, company=company, install_demo=False
        )
        journal = cls.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "bank")], limit=1
        )
        # Community copies the installed providers into each new company.
        provider = cls.env["payment.provider"].search(
            [("code", "=", "binance_merchant"), ("company_id", "=", company.id)],
            limit=1,
        ) or cls.env.ref(TEMPLATE).copy({"company_id": company.id})
        provider.journal_id = journal
        provider.write(
            {
                "binance_api_key": API_KEY,
                "binance_secret_key": SECRET,
                "binance_trade_prefix": "OES1",
                "state": "test",
            }
        )
        return company, provider

    def open_form(self, provider, user=None, topic=TOPIC):
        """R16: the decision form of ``topic``, as the button opens it."""
        user = user or self.admin
        action = (
            provider.with_user(user)
            .with_context(decision_topic=topic)
            .action_open_decision_form()
        )
        return self.env[action["res_model"]].with_user(user).browse(action["res_id"])

    def choose(self, provider, option, user=None):
        """Choose ``option`` in the DGII form; return what the button returns."""
        wizard = self.open_form(provider, user)
        line = wizard.line_ids.filtered(lambda line: line.option == option)
        self.assertEqual(len(line), 1)
        return line.action_choose()

    def dgii_decisions(self, provider):
        return provider.binance_decision_ids.filtered(lambda d: d.topic == TOPIC)
