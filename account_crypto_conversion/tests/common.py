# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of the conversion tests (spec, "Conversion (M3, with the
simulator)", and R91): the ledger's company of D.4, an exchange account
"Simulador", its BTC place and USD journal, a rule for BTC and the users
Ana Admin and Beto Admin. Everything is fictional."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.account_crypto_ledger.tests.common import CryptoLedgerCommon

ADMIN = "account_crypto_conversion.group_crypto_admin"
NOW = "2027-01-20 15:00:00"  # 11:00 in Santo Domingo, rate 61.00


class CryptoConversionCommon(CryptoLedgerCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["account_crypto_conversion"], ["es_DO"], overwrite=True
        )
        cls.env.user.group_ids += cls.env.ref(ADMIN)
        cls.ana = new_test_user(
            cls.env,
            login="ana_admin",
            name="Ana Admin",
            groups=f"base.group_user,{ADMIN}",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz="America/Santo_Domingo",
        )
        cls.beto = new_test_user(
            cls.env,
            login="beto_admin",
            name="Beto Admin",
            groups=f"base.group_user,{ADMIN}",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz="America/Santo_Domingo",
        )
        cls.make_policy()
        cls.sim_usd = cls.kraken_usd
        cls.sim_usd.name = "Simulador – USD"
        cls.p_sim = cls.env["account.crypto.place"].create(
            {
                "name": "Simulador – BTC",
                "coin_id": cls.btc.id,
                "kind": "exchange",
                "network": "internal",
                "account_id": cls.acc_btc_exchange.id,
            }
        )
        cls.account = cls.env["account.crypto.exchange.account"].create(
            {
                "name": "Simulador",
                "connector": "simulator",
                "sim_fee_pct": 0.40,
                "place_ids": [Command.link(cls.p_sim.id)],
                "journal_ids": [Command.link(cls.sim_usd.id)],
                "limit_max_conversion": 50000.00,
                "limit_max_day": 80000.00,
                "limit_min_conversion": 100.00,
                "max_deviation_pct": 1.00,
                "quote_validity": 30,
                "max_attempts": 3,
            }
        )
        cls.rule = cls.env["account.crypto.conversion.rule"].create(
            {
                "coin_id": cls.btc.id,
                "exchange_account_id": cls.account.id,
                "target_kind": "money",
                "target_currency_id": cls.usd.id,
                "share_pct": 100,
                "trigger": "on_receipt",
            }
        )
        cls.setting = cls.env["account.crypto.coin.setting"].create(
            {"coin_id": cls.btc.id, "on_receipt": "convert"}
        )
        cls.Conversion = cls.env["account.crypto.conversion"]
        cls.Log = cls.env["account.crypto.log"]
        cls.SimOrder = cls.env["account.crypto.simulator.order"]
        cls.cron = cls.env.ref("account_crypto_conversion.ir_cron_crypto_conversions")

    # the browser tours run on the real clock
    freeze_clock = True

    def setUp(self):
        super().setUp()
        if not self.freeze_clock:
            return
        self.frozen = freeze_time(NOW)
        self.frozen.start()
        self.addCleanup(lambda: self.frozen.stop())

    # ------------------------------------------------------------------
    def tick(self, when):
        """Move the frozen clock."""
        self.frozen.stop()
        self.frozen = freeze_time(when)
        self.frozen.start()

    def receipt_sim(self, quantity, when=None, place=None):
        """A receipt at "Simulador – BTC" through M1's API, worth
        50,000.00 USD per BTC at rate 61.00 (BTC = DOP 3,050,000.00)."""
        when = when or "2027-01-20 14:00:00"
        self.price(self.btc, "50000.00", when)
        atomic = self.btc._crypto_parse(quantity)
        cost = round(atomic / 10**8 * 3050000.00, 2)
        return self.receipt(place or self.p_sim, quantity, cost, when)

    def go_live(self):
        """Company switch on, account active and out of dry run (limits set,
        access check passed)."""
        self.company.crypto_live_conversions = True
        self.account.enabled = True
        self.account.action_check_access()
        self.account.dry_run = False

    def run_engine(self, live=True):
        Rule = self.env["account.crypto.conversion.rule"]
        if live:
            Rule = Rule.with_context(crypto_simulator_live=True)
        Rule._cron_run_conversions()
        self.env.invalidate_all()

    def queue(self, rule=None):
        return (rule or self.rule)._crypto_queue()

    def conversions(self, rule=None):
        return self.Conversion.search(
            [("rule_id", "=", (rule or self.rule).id)], order="id"
        )

    def btc_atomic(self, text):
        return self.btc._crypto_parse(text)
