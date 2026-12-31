# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string has a Spanish translation, with the wording
the spec gives (R39, R41, R43, R48)."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import CryptoReceiptCommon


@tagged("post_install", "-at_install")
class TestTranslations(CryptoReceiptCommon):
    def test_es_po_complete(self):
        """R4: every term of the POT is translated in es.po, none fuzzy, and
        both files have the same terms."""
        po = PoFileReader(file_path("payment_crypto_receipt/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("payment_crypto_receipt/i18n/payment_crypto_receipt.pot")
        ).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_spec_wording(self):
        """R39, R41, R43, R48: the Spanish wording the spec gives."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        Tx = es["payment.transaction"]

        def label(model, field):
            return es[model]._fields[field].get_description(es)["string"]

        self.assertEqual(
            label("payment.transaction", "crypto_pending"),
            "Cobro en criptoactivos pendiente",
        )
        self.assertEqual(
            label("payment.transaction", "crypto_movement_ids"),
            "Movimientos de criptoactivos",
        )
        self.assertEqual(
            label("account.payment", "crypto_movement_count"),
            "Movimientos de criptoactivos",
        )
        self.assertEqual(
            label("payment.provider", "crypto_place_ids"), "Criptoactivos"
        )
        self.assertEqual(
            label("payment.provider.crypto.place", "place_key"), "Clave"
        )
        self.assertEqual(
            label("payment.provider.crypto.place", "place_id"), "Ubicación"
        )
        self.assertEqual(
            Tx._crypto_message_no_place("BTC", "bitcoin", "BTCPay Ejemplo"),
            "Asigne una ubicación para BTC en la red bitcoin en el proveedor "
            "BTCPay Ejemplo.",
        )
        self.assertEqual(
            Tx._crypto_message_not_covered("BTC"),
            "El valor recibido en BTC no cubre el pago registrado.",
        )
        self.assertEqual(
            self.env.ref("payment_crypto_receipt.ir_cron_crypto_retry_receipts")
            .with_context(lang="es_DO")
            .name,
            "Criptoactivos: reintentar cobros pendientes",
        )
        self.assertEqual(
            self.env.ref("payment_crypto_receipt.mail_activity_type_crypto_receipt")
            .with_context(lang="es_DO")
            .name,
            "Cobro en criptoactivos pendiente",
        )
        self.assertEqual(
            dict(
                es["payment.provider.crypto.place"]._fields[
                    "network"
                ]._description_selection(es)
            )["internal"],
            "Interna (dentro del proveedor)",
        )
