# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every user-visible string of the module has a Spanish translation (spec
section 1)."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def _terms(self, name):
        return PoFileReader(file_path(f"payment_btcpay_setup/i18n/{name}")).pofile

    def test_every_term_in_spanish(self):
        """Every term of the module's own .pot has a non-empty, non-fuzzy
        Spanish translation in es.po (compared with the module's .pot, not
        with what other installed modules add to inherited models)."""
        exported = {
            entry.msgid for entry in self._terms("payment_btcpay_setup.pot")
        } - {""}
        self.assertTrue(exported)
        translated = {
            entry.msgid
            for entry in self._terms("es.po")
            if entry.msgstr.strip() and "fuzzy" not in entry.flags
        }
        self.assertFalse(sorted(exported - translated))

    def test_spanish_labels(self):
        """R71-R74, R96: the decisions, the options and the results read as
        the spec says."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_setup"], ["es_DO"], overwrite=True
        )
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        Choice = env["payment.btcpay.policy.choice"]
        self.assertEqual(
            list(dict(Choice._fields["policy"]._description_selection(env)).values()),
            [
                "Identificación del cliente en pagos con cripto",
                "Aviso sobre criptomonedas",
                "Base de los reembolsos de pagos aceptados",
                "Comisión de red cobrada al cliente",
            ],
        )
        options = dict(Choice._fields["option"]._description_selection(env))
        self.assertEqual(options["none"], "No pedir datos adicionales")
        self.assertEqual(
            options["threshold"],
            "Pedir nombre completo y cédula o RNC cuando el pago supere un monto",
        )
        self.assertEqual(options["show"], "Mostrar el aviso debajo de las monedas")
        self.assertEqual(options["hide"], "No mostrar el aviso")
        self.assertEqual(
            options["crypto_amount"], "La misma cantidad de cripto que pagó el cliente"
        )
        self.assertEqual(options["never"], "No cobrarla")
        self.assertEqual(
            options["btcpay"], "Dejar que BTCPay la cobre según su configuración"
        )
        Check = env["payment.btcpay.check"]
        self.assertEqual(
            dict(Check._fields["result"]._description_selection(env)),
            {
                "ok": "Correcto",
                "warning": "Aviso",
                "error": "Error",
                "skipped": "No comprobado",
            },
        )
        menu = env.ref("payment_btcpay_setup.menu_payment_btcpay_policy_choice")
        self.assertEqual(menu.name, "Decisiones legales y fiscales")
        self.assertEqual(
            env.ref("payment_btcpay_setup.menu_payment_btcpay_settings").name,
            "Pagos con cripto",
        )
        steps = [
            env["payment.provider"]._fields[f].get_description(env)["string"]
            for f in (
                "btcpay_step_address",
                "btcpay_step_connected",
                "btcpay_step_webhook",
                "btcpay_step_coins",
                "btcpay_step_rates",
                "btcpay_step_policies",
                "btcpay_step_test_payment",
                "btcpay_step_enabled",
            )
        ]
        self.assertEqual(
            steps,
            [
                "1. Dirección de BTCPay",
                "2. Conectado",
                "3. Webhook",
                "4. Monedas activas en BTCPay",
                "5. Tipos de cambio",
                "6. Decisiones legales y fiscales",
                "7. Pago de prueba",
                "8. Activado",
            ],
        )
