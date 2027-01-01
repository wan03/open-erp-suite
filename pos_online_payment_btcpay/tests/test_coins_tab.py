# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Slow coins at the counter: acceptance test 85 of the spec (R116)."""

from freezegun import freeze_time

from odoo.tests import Form, tagged

from odoo.addons.payment_btcpay_coins.tests.common import NOW, BTCPayCoinsCommon

MONERO = (
    "Monero puede tardar más de 10 minutos en confirmarse; no es adecuada para "
    "cobrar en caja."
)
BITCOIN = (
    "Bitcoin puede tardar más de 10 minutos en confirmarse; no es adecuada para "
    "cobrar en caja."
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestCoinsTab(BTCPayCoinsCommon):
    def _warning(self):
        self.b1.invalidate_recordset()
        return self.b1.with_context(lang="es_DO").btcpay_counter_warning

    def test_85_default_places_no_warning(self):
        """R116, R12: with the default places, no slow coin is at the counter
        and the coins tab has no warning."""
        self.assertFalse(self._warning())

    def test_85_monero_at_the_counter(self):
        """Test 85 (R116): adding Monero to place `pos` shows the warning; it
        is a warning, not a block: the row keeps the place."""
        row = self.availability(self.coin_xmr)
        row.place_ids += self.place["pos"]
        self.assertEqual(self._warning(), MONERO)
        self.assertIn(self.place["pos"], row.place_ids)

    def test_85_self_order_and_two_coins(self):
        """R116: place `self_order` counts as the counter too; each slow coin
        gets its own line. A fast coin never warns."""
        self.availability(self.coin_btc).place_ids += self.place["self_order"]
        self.availability(self.coin_xmr).place_ids += self.place["pos"]
        self.availability(self.coin_ln).place_ids += self.place["pos"]
        self.assertEqual(self._warning(), f"{BITCOIN}\n{MONERO}")
        self.remove_place(self.coin_xmr, "pos")
        self.assertEqual(self._warning(), BITCOIN)

    def test_85_usdt_ethereum(self):
        """R116: USDT (Ethereum) is slow at the counter (R12)."""
        self.b1.payment_method_ids += self.coin_eth
        self.availability(self.coin_eth).place_ids += self.place["pos"]
        self.assertIn("USDT (Ethereum) puede tardar más de 10 minutos", self._warning())

    def test_85_form_shows_the_warning(self):
        """R116: the provider form has the warning in its coins tab."""
        self.availability(self.coin_xmr).place_ids += self.place["pos"]
        form = Form(self.b1.with_context(lang="es_DO"))
        self.assertEqual(form.btcpay_counter_warning, MONERO)
