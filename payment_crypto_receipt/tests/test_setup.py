# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R41: the places of a provider, and the screens of R48."""

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CryptoReceiptCommon


@tagged("post_install", "-at_install")
class TestSetup(CryptoReceiptCommon):
    def test_place_key(self):
        """R41: a row of the tab "Criptoactivos" maps "<coin>:<network>" to a
        place of the provider's company."""
        keys = {row.place_key: row.place_id for row in self.btcpay.crypto_place_ids}
        self.assertEqual(
            keys,
            {
                "BTC:bitcoin": self.p_btc_w,
                "BTC:lightning": self.p_btc_ln,
                "XMR:monero": self.p_xmr_w,
            },
        )
        self.assertEqual(
            self.btcpay._crypto_place_for("BTC:lightning"), self.p_btc_ln
        )
        self.assertFalse(self.btcpay._crypto_place_for("USDT:internal"))
        self.assertEqual(self.binance._crypto_place_for("USDT:internal"), self.p_usdt_b)

    def test_place_of_the_row_coin(self):
        """R41: the place holds the row's coin."""
        with self.assertRaises(ValidationError) as caught:
            self.map_place(self.binance, self.btc, "bitcoin", self.p_usdt_b)
        self.assertEqual(
            caught.exception.args[0],
            "La ubicación debe ser del mismo criptoactivo que la fila.",
        )

    def test_one_row_per_key(self):
        """R41: one row per key and provider."""
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.map_place(self.btcpay, self.btc, "bitcoin", self.p_btc_w)
            self.env.flush_all()

    def test_place_of_the_same_company(self):
        """R41: the place belongs to the provider's company. The second
        company has its own bank journal (from its chart of accounts)."""
        other = self._create_company(name="Otra Tienda Ejemplo SRL")
        self.assertTrue(
            self.env["account.journal"].search(
                [("company_id", "=", other.id), ("type", "=", "bank")]
            )
        )
        account = self.env["account.account"].create(
            {
                "code": "1105.91",
                "name": "Criptoactivos BTC - otra empresa",
                "account_type": "asset_current",
                "company_ids": [(6, 0, other.ids)],
            }
        )
        place = (
            self.env["account.crypto.place"]
            .with_company(other)
            .create(
                {
                    "name": "Otra billetera – BTC",
                    "company_id": other.id,
                    "coin_id": self.btc.id,
                    "network": "bitcoin",
                    "account_id": account.id,
                }
            )
        )
        self.btcpay.crypto_place_ids.filtered(
            lambda row: row.place_key == "BTC:bitcoin"
        ).unlink()
        with self.assertRaises(UserError):
            self.map_place(self.btcpay, self.btc, "bitcoin", place)

    def test_screens(self):
        """R48: the provider form has the tab "Criptoactivos"; the transaction
        form has the section "Criptoactivos" with the receipts, the pending
        flag, its error and "Reintentar"; the payment form has the smart button
        "Movimientos de criptoactivos"."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        provider_arch = es["payment.provider"].get_view(
            self.env.ref("payment.payment_provider_form").id
        )["arch"]
        self.assertIn('string="Criptoactivos"', provider_arch)
        self.assertIn('name="crypto_place_ids"', provider_arch)
        tx_arch = es["payment.transaction"].get_view(
            self.env.ref("payment.payment_transaction_form").id
        )["arch"]
        for text in (
            'name="crypto_movement_ids"',
            'name="crypto_pending"',
            'name="crypto_error"',
            'name="action_crypto_retry"',
            "Reintentar",
            "Cobro en criptoactivos pendiente",
            "Criptoactivos",
        ):
            self.assertIn(text, tx_arch)
        payment_arch = es["account.payment"].get_view(
            self.env.ref("account.view_account_payment_form").id
        )["arch"]
        self.assertIn('name="action_view_crypto_movements"', payment_arch)
        self.assertIn("Movimientos de criptoactivos", payment_arch)
