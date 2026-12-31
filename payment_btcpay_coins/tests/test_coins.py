# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Coins, places, availability rows, provider settings, secrets and the change
log (spec sections 3, 4, 5.1 and 7; acceptance tests 1-4, 18, 19, 43, 45)."""

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins import post_init_hook, uninstall_hook

from .common import NOW, BTCPayCoinsCommon

COINS = {
    # code: (name, method ids, refund route, address rule, active)
    "btcpay_btc": ("Bitcoin", ["BTC-CHAIN"], "btcpay", False, True),
    "btcpay_btc_ln": (
        "Bitcoin Lightning",
        ["BTC-LN", "BTC-LNURL"],
        "btcpay",
        False,
        True,
    ),
    "btcpay_usdt_tron": ("USDT (Tron)", ["USDT-TRON"], "manual", "tron", True),
    "btcpay_usdt_eth": ("USDT (Ethereum)", ["USDT-ETHEREUM"], "manual", "evm", True),
    "btcpay_usdt_polygon": ("USDT (Polygon)", ["USDT-POLYGON"], "manual", "evm", True),
    "btcpay_usdt_bsc": ("USDT (BNB Smart Chain)", ["USDT-BSC"], "manual", "evm", False),
    "btcpay_usdt_liquid": ("USDT (Liquid)", ["USDT-CHAIN"], "manual", "liquid", True),
    "btcpay_xmr": ("Monero", ["XMR-CHAIN"], "manual", "monero", True),
}


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestCoins(BTCPayCoinsCommon):
    def test_01_coins_and_places(self):
        """Test 1 (R1, R13, R79): eight coins with their BTCPay method ids,
        refund routes and address rules; USDT on BNB Smart Chain archived;
        eight places with their Spanish names."""
        Method = self.env["payment.method"].with_context(
            active_test=False, lang="es_DO"
        )
        coins = Method.search([("is_btcpay_coin", "=", True)])
        self.assertEqual(set(coins.mapped("code")), set(COINS))
        for coin in coins:
            name, ids, route, rule, active = COINS[coin.code]
            self.assertEqual(coin.name, name)
            self.assertEqual(coin._btcpay_method_code_list(), ids)
            self.assertEqual(coin.btcpay_refund_route, route)
            self.assertEqual(coin.btcpay_address_rule, rule)
            self.assertEqual(coin.support_refund, "partial")
            self.assertFalse(coin.support_tokenization)
            self.assertFalse(coin.support_express_checkout)
            self.assertEqual(coin.support_manual_capture, "none")
            self.assertTrue(coin.is_primary)
            self.assertTrue(coin.image)
            if coin.code != "btcpay_xmr" and coin.code not in (
                "btcpay_btc",
                "btcpay_btc_ln",
                "btcpay_usdt_tron",
            ):
                # Not linked in the test data: the shipped value.
                self.assertEqual(coin.active, active, coin.code)
        places = self.env["payment.btcpay.place"].with_context(lang="es_DO").search([])
        self.assertEqual(
            {p.code: p.name for p in places},
            {
                "shop": "Tienda en línea",
                "quotation": "Cotizaciones y pedidos en el portal",
                "invoice": "Facturas en el portal",
                "link": "Enlaces de pago",
                "donation": "Donaciones",
                "pos": "Punto de venta: pago en línea",
                "self_order": "Autopedido: pago en línea",
                "contract": "Facturas de contratos",
            },
        )

    def test_02_install_and_uninstall_hooks(self):
        """Test 2 (R7): installing the module moves a provider from the
        generic method to Bitcoin and Bitcoin Lightning; its uninstall hook
        links the generic method back."""
        company = self.env["res.company"].create({"name": "Otra Empresa"})
        self.env["account.journal"].with_company(company).create(
            {"name": "Banco B0", "type": "bank", "code": "BNKB0"}
        )
        b0 = self.b1.copy(
            {
                "name": "B0",
                "company_id": company.id,
                "state": "test",
                "payment_method_ids": [Command.set(self.generic.ids)],
            }
        )
        self.assertEqual(
            b0.with_context(active_test=False).payment_method_ids, self.generic
        )
        post_init_hook(self.env)
        self.assertEqual(
            b0.with_context(active_test=False).payment_method_ids,
            self.coin_btc | self.coin_ln,
        )
        self.assertEqual(
            self.availability(self.coin_btc, b0).place_ids,
            self.env["payment.btcpay.place"].search(
                [("code", "not in", ("pos", "self_order"))]
            ),
        )
        uninstall_hook(self.env)
        self.assertIn(
            self.generic, b0.with_context(active_test=False).payment_method_ids
        )

    def test_03_only_coins(self):
        """Test 3 (R2): linking Community's card method to a BTCPay provider is
        refused."""
        card = self.env.ref("payment.payment_method_card")
        with self.assertRaisesRegex(
            ValidationError, "Este proveedor solo acepta monedas de BTCPay."
        ):
            self.b1.with_context(lang="es_DO").payment_method_ids += card
        # From the method's side as well.
        with self.assertRaisesRegex(
            ValidationError, "Este proveedor solo acepta monedas de BTCPay."
        ):
            card.with_context(lang="es_DO").provider_ids += self.b1
        # The generic method of the base module is allowed (R7).
        self.b1.payment_method_ids += self.generic

    def test_04_availability_rows(self):
        """Test 4 (R3, R12, R18): linking a coin creates its availability row
        with the default places and no bounds; the coins tab shows whether
        BTCPay has it and its rate; unlinking archives the row; only Settings
        administrators edit rows."""
        self.b1.payment_method_ids += self.coin_eth
        row = self.availability(self.coin_eth)
        self.assertTrue(row.active)
        self.assertEqual(
            set(row.place_ids.mapped("code")),
            {"shop", "quotation", "invoice", "link", "donation", "contract"},
        )
        self.assertFalse(row.minimum_amount)
        self.assertFalse(row.maximum_amount)
        self.assertIn(row, self.b1.btcpay_availability_ids)
        self.assertFalse(row.is_active_in_store)  # not in the snapshot
        self.assertEqual(row.rate, 59.0)  # USDT_DOP
        self.assertEqual(row.refund_route, "manual")
        self.assertTrue(self.availability(self.coin_btc).is_active_in_store)
        with self.assertRaises(AccessError):
            row.with_user(self.acc).write({"minimum_amount": 10.0})
        self.b1.payment_method_ids -= self.coin_eth
        self.assertFalse(row.active)
        # Linking it again brings the same row back.
        self.b1.payment_method_ids += self.coin_eth
        self.assertTrue(row.active)
        self.assertEqual(len(self.availability(self.coin_eth)), 1)

    def test_04b_default_places(self):
        """R12: fast coins are also offered at the counter by default."""
        for coin, counter in (
            (self.coin_btc, False),
            (self.coin_ln, True),
            (self.coin_tron, True),
            (self.coin_xmr, False),
        ):
            codes = set(self.availability(coin).place_ids.mapped("code"))
            self.assertEqual({"pos", "self_order"} <= codes, counter, coin.code)
            self.assertTrue({"shop", "invoice", "link", "contract"} <= codes)

    def test_19_settings_bounds(self):
        """Test 19 (R21-R23): payment window 5 to 120 minutes, monitoring 1 to
        168 hours; the form says what each coin waits for."""
        for values in (
            {"btcpay_payment_window": 4},
            {"btcpay_payment_window": 121},
            {"btcpay_monitoring_hours": 0},
            {"btcpay_monitoring_hours": 169},
        ):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.b1.write(values)
        provider = self.b1.with_context(lang="es_DO")
        self.assertEqual(
            provider.btcpay_speed_summary,
            "Bitcoin: 1 confirmación · USDT: 6 bloques · USDT (Liquid): 1 "
            "confirmación · Monero: según el ajuste de la tienda en BTCPay · "
            "Lightning: al instante",
        )
        self.b1.btcpay_speed_policy = "LowSpeed"
        provider.invalidate_recordset()
        self.assertTrue(
            provider.btcpay_speed_summary.startswith(
                "Bitcoin: 6 confirmaciones · USDT: 20 bloques"
            )
        )
        self.assertEqual(
            dict(
                self.env["payment.provider"]
                .with_context(lang="es_DO")
                ._fields["btcpay_speed_policy"]
                ._description_selection(self.env(context={"lang": "es_DO"}))
            ),
            {
                "MediumSpeed": "Normal",
                "LowMediumSpeed": "Más seguro",
                "LowSpeed": "Máxima seguridad",
            },
        )

    def test_43_secrets(self):
        """Test 43 (R66): only Settings administrators read the API key; the
        form shows its last four characters."""
        for user in (self.billing, self.acc):
            with self.assertRaises(AccessError):
                self.b1.with_user(user).read(["btcpay_api_key"])
            with self.assertRaises(AccessError):
                self.b1.with_user(user).read(["btcpay_webhook_secret"])
        provider = self.b1.with_context(lang="es_DO")
        self.assertEqual(provider.btcpay_api_key_hint, "Termina en …0001")
        self.assertEqual(provider.btcpay_webhook_secret_hint, "Termina en …cret")
        self.assertFalse(self.b1.copy().btcpay_api_key)

    @mute_logger("odoo.addons.payment_btcpay_coins.models.payment_provider")
    def test_45_change_log(self):
        """Test 45 (R68): changing the API key and the payment window writes
        two rows; key values are never stored; nobody deletes the rows."""
        Audit = self.env["payment.btcpay.audit"]
        before = Audit.search([("provider_id", "=", self.b1.id)])
        with Form(self.b1.with_context(btcpay_skip_webhook_sync=True)) as form:
            form.btcpay_payment_window = 20
        self.b1.with_context(
            btcpay_skip_webhook_sync=True
        ).btcpay_api_key = "TEST-API-KEY-0002"
        rows = (
            Audit.with_context(lang="es_DO").search([("provider_id", "=", self.b1.id)])
            - before
        )
        found = {(r.field_label, r.old_value, r.new_value) for r in rows}
        self.assertEqual(
            found,
            {
                ("Tiempo para pagar (minutos)", "15", "20"),
                ("Clave de API", "(cambiado)", "(cambiado)"),
            },
        )
        self.assertEqual(rows.user_id, self.admin)
        self.assertEqual(set(rows.mapped("changed_at")), {fields.Datetime.now()})
        self.assertNotIn("TEST-API-KEY", " ".join(rows.mapped("new_value")))
        with self.assertRaises(AccessError):
            rows.with_user(self.admin).unlink()
        with self.assertRaises(AccessError):
            rows.with_user(self.acc).read(["field_label"])

    def test_68_coin_changes_logged(self):
        """R68: linked coins and availability rows are logged."""
        Audit = self.env["payment.btcpay.audit"]
        before = Audit.search([])
        self.b1.payment_method_ids += self.coin_eth
        self.availability(self.coin_btc).minimum_amount = 1000.0
        rows = Audit.search([]) - before
        self.assertTrue(rows.filtered(lambda r: "USDT (Ethereum)" in r.new_value))
        minimum = rows.filtered(lambda r: r.coin_id == self.coin_btc)
        self.assertEqual(minimum.new_value, "1000.0")

    def test_r7_default_methods(self):
        """R7: the default methods of a BTCPay provider are the two Bitcoin
        coins."""
        self.assertEqual(
            self.b1._get_default_payment_method_codes(),
            {"btcpay_btc", "btcpay_btc_ln"},
        )

    def test_r57_responsible(self):
        """R57: the review responsible defaults to the user who enables the
        provider."""
        provider = self.b1.copy({"state": "disabled", "btcpay_review_user_id": False})
        provider.with_user(self.admin).state = "test"
        self.assertEqual(provider.btcpay_review_user_id, self.admin)
