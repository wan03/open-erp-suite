# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Connection test, checklist and guide (spec section 10; acceptance tests
64-73)."""

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import API_KEY, NOW, PERMISSIONS

from .common import PUBLIC_URL, BTCPaySetupCommon

ALL = [f"C{n}" for n in range(1, 13)]
_LOGGERS = (
    "odoo.addons.payment_btcpay_coins.models.payment_provider",
    "odoo.addons.payment_btcpay_setup.models.payment_provider",
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestConnectionTest(BTCPaySetupCommon):
    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", PUBLIC_URL)

    def assertNoSecret(self, results):
        for _result, message in results.values():
            self.assertNotIn(API_KEY, message)
            self.assertNotIn("test-webhook-secret", message)

    def test_64_all_correct(self):
        """Test 64 (R96, R100): with choices and the fake's defaults every check
        passes; the time and the user are kept; only GET calls were made."""
        self.with_choices()
        self.fake.store["networkFeeMode"] = "Never"
        results = self.run_connection_test()
        self.assertEqual(list(results), ALL)
        self.assertEqual(
            {code: result for code, (result, _m) in results.items()},
            dict.fromkeys(ALL, "ok"),
        )
        self.assertEqual(self.b1.btcpay_checked_at, fields.Datetime.to_datetime(NOW))
        self.assertEqual(self.b1.btcpay_checked_by_id, self.admin)
        self.assertTrue(self.fake.calls)
        self.assertEqual({call["method"] for call in self.fake.calls}, {"GET"})
        self.assertFalse(self.fake.calls_to("GET", "/invoices"))
        self.assertIn("Tienda Demo", results["C5"][1])
        result_labels = dict(
            self.env["payment.btcpay.check"]
            .with_context(lang="es_DO")
            ._fields["result"]
            ._description_selection(self.env(context={"lang": "es_DO"}))
        )
        self.assertEqual(
            result_labels,
            {
                "ok": "Correcto",
                "warning": "Aviso",
                "error": "Error",
                "skipped": "No comprobado",
            },
        )
        self.assertNoSecret(results)

    def test_65_server_down(self):
        """Test 65 (R96, R97): BTCPay does not answer: C2 fails naming the
        address and says what to do; C3-C11 are not checked."""
        self.fake.down = True
        results = self.run_connection_test()
        self.assertEqual(results["C1"][0], "ok")
        self.assertEqual(results["C2"][0], "error")
        self.assertIn("btcpay.ejemplo.test", results["C2"][1])
        self.assertIn("Revise la dirección", results["C2"][1])
        for code in ALL[2:11]:
            self.assertEqual(results[code][0], "skipped", code)
        self.assertEqual(results["C12"][0], "warning")
        self.assertNoSecret(results)
        self.b1.invalidate_recordset()
        self.assertTrue(self.b1.btcpay_step_address)
        self.assertFalse(self.b1.btcpay_step_connected)

    def test_66_bad_key(self):
        """Test 66 (R96): the key is refused."""
        self.fake.failures[("GET", "/api-keys/current")] = 401
        results = self.run_connection_test()
        self.assertEqual(
            results["C3"],
            (
                "error",
                "La clave de API no es válida o fue borrada. Conecte BTCPay de nuevo.",
            ),
        )
        for code in ("C4", "C5", "C6", "C7", "C9", "C10", "C11"):
            self.assertEqual(results[code][0], "skipped", code)
        self.assertNoSecret(results)

    def test_67_version_and_nodes(self):
        """Test 67 (R96): an old BTCPay, then a Monero node that is down."""
        self.fake.server_info["version"] = "1.13.7"
        results = self.run_connection_test()
        self.assertEqual(results["C6"][0], "error")
        self.assertIn(
            "Se necesita BTCPay Server 2.0 o posterior (tiene 1.13.7).",
            results["C6"][1],
        )
        self.fake.server_info["version"] = "2.5.1"
        self.fake.server_info["syncStatus"][1]["available"] = False
        results = self.run_connection_test()
        self.assertEqual(results["C6"][0], "error")
        self.assertIn(
            "Monero: el nodo o la billetera de BTCPay no está disponible.",
            results["C6"][1],
        )
        self.assertNotIn("Bitcoin:", results["C6"][1])

    def test_68_local_database(self):
        """Test 68 (R96): BTCPay cannot reach a database on localhost."""
        self.env["ir.config_parameter"].sudo().set_param(
            "web.base.url", "http://localhost:8069"
        )
        results = self.run_connection_test()
        self.assertEqual(results["C8"][0], "error")
        self.assertIn(
            "BTCPay no podrá avisar a esta base de datos: la dirección "
            "http://localhost:8069 no es accesible desde Internet.",
            results["C8"][1],
        )
        for url in (
            "https://192.168.1.20",
            "https://odoo.local",
            "https://servidor.lan",
            "http://erp.ejemplo.test",
        ):
            self.env["ir.config_parameter"].sudo().set_param("web.base.url", url)
            self.b1.invalidate_recordset()
            self.assertEqual(self.run_connection_test()["C8"][0], "error", url)

    def test_69_plugin_missing(self):
        """Test 69 (R96, R4): Monero is neither on the store nor supported by
        the server: its plugin is missing; the store snapshot is refreshed."""
        self._set_snapshot(["BTC-CHAIN"], "2026-12-01 09:00:00")
        self.fake.store_methods = ["BTC-CHAIN", "BTC-LN", "USDT-TRON"]
        self.fake.server_info["supportedPaymentMethods"].remove("XMR-CHAIN")
        results = self.run_connection_test()
        self.assertEqual(results["C9"][0], "error")
        self.assertIn(
            "El complemento de Monero no está instalado en BTCPay.", results["C9"][1]
        )
        self.assertEqual(
            self.b1.btcpay_store_methods_read_at, fields.Datetime.to_datetime(NOW)
        )
        self.assertEqual(
            self.b1._btcpay_snapshot_codes(), {"BTC-CHAIN", "BTC-LN", "USDT-TRON"}
        )

    def test_69b_coin_not_enabled(self):
        """R96 C9: a coin the server supports but the store has not enabled."""
        self.fake.store_methods = ["BTC-CHAIN", "BTC-LN", "XMR-CHAIN"]
        results = self.run_connection_test()
        self.assertEqual(results["C9"][0], "error")
        self.assertIn(
            "USDT (Tron) no está activada en la tienda de BTCPay.", results["C9"][1]
        )

    @mute_logger(*_LOGGERS)
    def test_70_rate_missing(self):
        """Test 70 (R96, R5): no BTC_DOP rate."""
        del self.fake.rates["BTC_DOP"]
        results = self.run_connection_test()
        self.assertEqual(results["C10"][0], "error")
        self.assertIn(
            "BTCPay no tiene tipo de cambio para BTC_DOP. Configure una regla de "
            "cambio en la tienda de BTCPay.",
            results["C10"][1],
        )
        self.assertNotIn("XMR_DOP", results["C10"][1])

    def test_71_network_fee(self):
        """Test 71 (R74, R96): the store charges the network fee although the
        business chose not to; without a choice it is not checked (R78)."""
        results = self.run_connection_test()
        self.assertEqual(results["C11"][0], "ok")
        self.with_choices(fee="never")
        results = self.run_connection_test()
        self.assertEqual(results["C11"][0], "error")
        self.assertIn(
            "La tienda cobra comisión de red al cliente, pero usted eligió no "
            "cobrarla.",
            results["C11"][1],
        )
        self.fake.store["networkFeeMode"] = "Never"
        self.fake.store["paymentTolerance"] = 5
        results = self.run_connection_test()
        self.assertEqual(results["C11"][0], "warning")
        self.assertIn(
            "La tienda acepta pagos incompletos; este sistema envía tolerancia 0 en "
            "cada pago.",
            results["C11"][1],
        )

    def test_96_address_key_permissions_store_webhook(self):
        """R96 C1, C4, C5, C7: what is wrong and what to do."""
        self.fake.webhook["authorizedEvents"]["specificEvents"] = ["InvoiceSettled"]
        results = self.run_connection_test()
        self.assertEqual(results["C7"][0], "error")
        self.assertIn("Registrar webhook de nuevo", results["C7"][1])
        self.fake.webhook["url"] = "https://otra.ejemplo.test/payment/btcpay/webhook"
        results = self.run_connection_test()
        self.assertIn(
            "El aviso automático (webhook) no existe o no apunta a esta base de datos.",
            results["C7"][1],
        )
        self.fake.failures[("GET", "/stores/STORE1")] = 404
        results = self.run_connection_test()
        self.assertEqual(results["C5"][0], "error")
        self.assertIn(
            "La tienda STORE1 no existe o la clave no tiene acceso a ella.",
            results["C5"][1],
        )
        # Written directly: saving an address makes the provider call it.
        self.env.cr.execute(
            "UPDATE payment_provider SET btcpay_location = %s WHERE id = %s",
            ["ftp://btcpay.ejemplo.test", self.b1.id],
        )
        self.b1.invalidate_recordset()
        results = self.run_connection_test()
        self.assertEqual(results["C1"][0], "error")
        self.assertIn(
            "La dirección de BTCPay debe empezar por https://.", results["C1"][1]
        )
        self.assertEqual(results["C2"][0], "skipped")
        self.assertNoSecret(results)

    def test_96_permissions(self):
        """R96 C4: a missing permission, then a key for every store."""
        self.fake.key_permissions = [
            f"{p}:STORE1" for p in PERMISSIONS if p != "btcpay.store.canviewinvoices"
        ]
        results = self.run_connection_test()
        self.assertEqual(results["C4"][0], "error")
        self.assertIn(
            "A la clave le faltan permisos: btcpay.store.canviewinvoices. Conecte "
            "BTCPay de nuevo.",
            results["C4"][1],
        )
        self.fake.key_permissions = list(PERMISSIONS)
        results = self.run_connection_test()
        self.assertEqual(results["C4"][0], "warning")
        self.assertIn(
            "La clave sirve para todas las tiendas del servidor", results["C4"][1]
        )

    def test_96_policies_error_when_enabled(self):
        """R96 C12: a missing choice is a warning in test mode and an error on
        a provider already enabled (for example before this module)."""
        self.assertEqual(self.run_connection_test()["C12"][0], "warning")
        self.env.cr.execute(
            "UPDATE payment_provider SET state = 'enabled' WHERE id = %s",
            [self.b1.id],
        )
        self.b1.invalidate_recordset()
        self.assertEqual(self.run_connection_test()["C12"][0], "error")

    def test_96_button(self):
        """R96: the form's connection test button runs the twelve checks."""
        arch = self.env["payment.provider"].get_view(
            self.env.ref("payment.payment_provider_form").id
        )["arch"]
        self.assertIn('name="action_btcpay_run_connection_test"', arch)
        self.assertIn('name="btcpay_check_ids"', arch)

    def test_96_timeout(self):
        """R96: every call of the connection test waits 10 seconds at most."""
        client = self.b1.with_context(btcpay_connection_test=True)._btcpay_client()
        self.assertEqual(client.timeout, 10)

    def test_72_checklist(self):
        """Test 72 (R97): after a passing test and a done test-mode payment,
        steps 1-7 are marked and step 8 is not."""
        self.with_choices()
        self.fake.store["networkFeeMode"] = "Never"
        self.run_connection_test()
        tx = (
            self.env["payment.transaction"]
            .with_context(btcpay_skip_offer_check=True)
            .create(
                {
                    "provider_id": self.b1.id,
                    "payment_method_id": self.coin_btc.id,
                    "partner_id": self.p1.id,
                    "amount": 100.0,
                    "currency_id": self.dop.id,
                    "reference": "PRUEBA-1",
                }
            )
        )
        self.assertTrue(tx.btcpay_test_mode)
        self.b1.invalidate_recordset()
        self.assertFalse(self.b1.btcpay_step_test_payment)
        tx._set_done()
        self.b1.invalidate_recordset()
        steps = [
            self.b1.btcpay_step_address,
            self.b1.btcpay_step_connected,
            self.b1.btcpay_step_webhook,
            self.b1.btcpay_step_coins,
            self.b1.btcpay_step_rates,
            self.b1.btcpay_step_policies,
            self.b1.btcpay_step_test_payment,
            self.b1.btcpay_step_enabled,
        ]
        self.assertEqual(steps, [True] * 7 + [False])
        self.b1.state = "enabled"
        self.b1.invalidate_recordset()
        self.assertTrue(self.b1.btcpay_step_enabled)

    def test_98_guide(self):
        """R98: the guide opens for Settings administrators and has every step
        of section 10.2, in Spanish."""
        action = self.b1.with_user(self.admin).action_btcpay_open_guide()
        self.assertEqual(action["res_model"], "payment.btcpay.setup.guide")
        guide = (
            self.env["payment.btcpay.setup.guide"]
            .with_user(self.admin)
            .with_context(lang="es_DO")
            .create({})
        )
        content = str(guide.content)
        for heading in (
            "1. Qué necesita",
            "2. Tamaño del servidor",
            "3. Billetera",
            "4. Lightning",
            "5. USDT",
            "6. Monero",
            "7. Tipo de cambio",
            "8. Conectar",
            "9. Monedas y lugares",
            "10. Tiempos",
            "11. Decisiones legales y fiscales",
            "12. Pago de prueba",
            "13. Día a día",
        ):
            self.assertIn(heading, content)
        self.assertIn("No es asesoría legal", content)
        self.assertIn("BTCPAYGEN_CRYPTO2=xmr", content)
        self.assertEqual(
            self.env.ref(
                "payment_btcpay_setup.action_payment_btcpay_setup_guide"
            ).group_ids,
            self.env.ref("base.group_system"),
        )
