# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string of M7 has a Spanish translation, with the
wording the spec gives (R89)."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import BinanceReceiptCommon

MODULE = "payment_binance_merchant_crypto_receipt"


@tagged("post_install", "-at_install")
class TestTranslations(BinanceReceiptCommon):
    def test_es_po_complete(self):
        """R4: every term of the module's own POT is translated in es.po,
        none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_spec_wording(self):
        """R89 and our messages, in Spanish."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        Provider = es["payment.provider"]
        self.assertEqual(
            Provider._crypto_binance_message_blocked(),
            "Llamada de red bloqueada durante las pruebas",
        )
        self.assertEqual(
            Provider._crypto_binance_message_answer("PREPAY-1"),
            "Binance Pay no devolvió los datos del pedido PREPAY-1.",
        )
