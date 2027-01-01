# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R4: every user-visible string of M6 has a Spanish translation, with the
wording the spec gives (R49, R89)."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import BTCPayReceiptCommon

MODULE = "payment_btcpayserver_crypto_receipt"


@tagged("post_install", "-at_install")
class TestTranslations(BTCPayReceiptCommon):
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
        """R49, R89: the Spanish wording of the spec, and of our labels and
        messages."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        Provider = es["payment.provider"]
        Tx = es["payment.transaction"]

        def label(model, field):
            return es[model]._fields[field].get_description(es)["string"]

        def help_text(model, field):
            return es[model]._fields[field].get_description(es)["help"]

        self.assertEqual(
            label("payment.provider", "btcpay_crypto_api_key"),
            "Clave de API de solo lectura",
        )
        self.assertIn(
            "btcpay.store.canviewinvoices",
            help_text("payment.provider", "btcpay_crypto_api_key"),
        )
        self.assertIn(
            "sin ningún otro permiso",
            help_text("payment.provider", "btcpay_crypto_api_key"),
        )
        self.assertEqual(
            label("account.crypto.movement", "btcpay_payment_fee"),
            "Comisión del pago en BTCPay",
        )
        self.assertEqual(
            Tx._crypto_btcpay_message_currency("DOP", "USD"),
            "La moneda de la factura de BTCPay (DOP) no coincide con la del pago "
            "(USD).",
        )
        self.assertEqual(
            Provider._crypto_btcpay_message_blocked(),
            "Llamada de red bloqueada durante las pruebas",
        )
        self.assertEqual(
            Provider._crypto_btcpay_message_unreachable("timeout"),
            "BTCPay Server no respondió (timeout).",
        )
        self.assertEqual(
            Tx._crypto_btcpay_message_network("DOGE-CHAIN"),
            "No se reconoce la red del medio de pago DOGE-CHAIN de BTCPay.",
        )
        self.assertEqual(
            Provider._crypto_btcpay_message_path("POST /stores/x/invoices"),
            "Ruta no permitida por diseño: POST /stores/x/invoices",
        )
        # the view's help paragraph
        arch = es.ref(f"{MODULE}.payment_provider_form").arch
        self.assertIn("Use una clave sin ningún otro permiso", arch)
