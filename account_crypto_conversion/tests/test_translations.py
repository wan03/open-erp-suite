# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string of the module has a Spanish translation,
with the wording the spec gives."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import CryptoConversionCommon


@tagged("post_install", "-at_install")
class TestTranslations(CryptoConversionCommon):
    def test_es_po_complete(self):
        """R4: every term of the POT is translated in es.po, none fuzzy, and
        both files have the same terms."""
        po = PoFileReader(file_path("account_crypto_conversion/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("account_crypto_conversion/i18n/account_crypto_conversion.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def selection(self, model, field):
        return dict(self.env[model]._fields[field]._description_selection(self.env))

    def label(self, model, field):
        return self.env[model]._fields[field].get_description(self.env)["string"]

    def test_r4_spec_wording(self):
        """R4: the Spanish labels of sections F and G, the terms table and the
        Data section (R45, R52, R54, R56, R58, R62, R64, R67, R90)."""
        self.assertEqual(
            self.selection("account.crypto.conversion", "state"),
            {
                "draft": "Borrador",
                "quoted": "Cotizada",
                "submitted": "Enviada",
                "partially_filled": "Ejecutada en parte",
                "filled": "Ejecutada",
                "simulated": "Simulada",
                "price_moved": "Precio fuera de rango",
                "limit_reached": "Límite diario alcanzado",
                "waiting_funds": "Esperando fondos",
                "failed": "Fallida",
                "cancelled": "Cancelada",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.conversion.rule", "trigger"),
            {
                "on_receipt": "Al recibir",
                "threshold": "Al superar un monto",
                "schedule": "Programada",
            },
        )
        on_receipt = self.selection("account.crypto.coin.setting", "on_receipt")
        self.assertEqual(on_receipt["hold"], "Mantener")
        self.assertEqual(on_receipt["convert"], "Convertir")
        self.assertEqual(
            self.selection("account.crypto.exchange.account", "connector")["simulator"],
            "Simulador (sin exchange)",
        )
        self.assertEqual(
            self.selection("account.crypto.log", "kind")["simulated_order"],
            "Orden simulada",
        )
        self.assertEqual(
            self.selection("account.crypto.log", "kind")["change_request"],
            "Solicitud de cambio",
        )
        self.assertEqual(
            self.label("res.company", "crypto_live_conversions"),
            "Permitir conversiones reales",
        )
        self.assertEqual(
            self.label("res.company", "crypto_two_person"),
            "Exigir aprobación de una segunda persona",
        )
        self.assertEqual(
            self.label("account.crypto.conversion.rule", "min_keep_text"),
            "Saldo mínimo a conservar",
        )
        self.assertEqual(
            self.label("account.crypto.exchange.account", "withdraw_attested"),
            "Confirmo que esta clave no tiene permiso de retiro",
        )
        self.assertEqual(
            self.label("account.crypto.exchange.account", "dry_run"), "Simulación"
        )
        group = self.env.ref("account_crypto_conversion.group_crypto_admin")
        self.assertEqual(
            group.with_context(lang="es_DO").name,
            "Administrador de tesorería en criptoactivos",
        )
        for xmlid, name in (
            ("menu_crypto_exchange_accounts", "Cuentas de exchange"),
            ("menu_crypto_conversion_rules", "Reglas de conversión"),
            ("menu_crypto_change_requests", "Solicitudes de cambio"),
            ("menu_crypto_conversions", "Conversiones"),
        ):
            self.assertEqual(
                self.env.ref(f"account_crypto_conversion.{xmlid}")
                .with_context(lang="es_DO")
                .name,
                name,
            )
        self.assertEqual(
            self.cron.with_context(lang="es_DO").name,
            "Criptoactivos: ejecutar conversiones",
        )

    def test_292_wording(self):
        """Issue #292: the Spanish of what a refusal shows: the log kinds, the
        fields on the account and the rule, and the rule's button."""
        kinds = self.selection("account.crypto.log", "kind")
        self.assertEqual(kinds["refusal"], "Rechazo del exchange")
        self.assertEqual(kinds["retry"], "Reintento por una persona")
        self.assertEqual(
            self.label("account.crypto.exchange.account", "key_refused_at"),
            "Clave rechazada el",
        )
        self.assertEqual(
            self.label("account.crypto.exchange.account", "key_refused_reason"),
            "Rechazo del exchange",
        )
        self.assertEqual(
            self.label("account.crypto.conversion.rule", "refused_conversion_id"),
            "Conversión rechazada por el exchange",
        )
        arch = (
            self.env.ref(
                "account_crypto_conversion.account_crypto_conversion_rule_view_form"
            )
            .with_context(lang="es_DO")
            .arch
        )
        self.assertIn('string="Reintentar"', arch)
