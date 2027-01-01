# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The Kraken part of the exchange account form (R72), in a browser with
Spanish active (standards/testing.md), against the fake Kraken."""

from odoo.tests import HttpCase, tagged

from .common import KrakenCommon

ACTION = "/odoo/action-account_crypto_conversion.account_crypto_exchange_account_action"


@tagged("post_install", "-at_install")
class TestTours(KrakenCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "web", "mail", "account"], ["es_DO"], overwrite=False
        )
        cls.ana.write({"lang": "es_DO"})

    freeze_clock = False

    def test_tour_kraken_markets(self):
        """R72, R64: Ana Admin opens "Kraken Ejemplo", clicks "Actualizar
        mercados" and sees the market of the BTC place in Spanish, then
        checks the key's permissions."""
        self.start_tour(
            f"{ACTION}/{self.kraken.id}",
            "account_crypto_conversion_kraken_markets_tour",
            login="ana_admin",
        )
        line = self.kraken.kraken_market_ids
        self.assertEqual(line.market, "XBTUSD")
        self.assertEqual(line.status, "online")
        self.assertTrue(self.kraken.access_passed)
        self.assertTrue(self.fake.calls("GetApiKeyInfo"))
