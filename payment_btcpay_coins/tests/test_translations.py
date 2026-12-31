# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every user-visible string of the module has a Spanish translation (spec
section 1, issue #254)."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, TranslationModuleReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def _defined_elsewhere(self, name, res_id):
        """Whether an exported term is the label, help or selection of a
        field that another installed module adds to a model of this module
        (``rating`` adds its ratings to every model with a chatter, #295)."""
        if not name.startswith("ir.model.fields"):
            return False
        record = self.env.ref(res_id, raise_if_not_found=False)
        if record is None:
            return False
        if record._name == "ir.model.fields.selection":
            record = record.field_id
        if record._name != "ir.model.fields" or record.model not in self.env:
            return False
        field = self.env[record.model]._fields.get(record.name)
        return bool(field) and field._module != "payment_btcpay_coins"

    def test_every_term_in_spanish(self):
        """Every term of the module's own .pot, and every term the module
        exports for its own code (models, views, data, Python code,
        JavaScript), has a non-empty, non-fuzzy translation in es.po. Fields
        that other installed modules add to its models are theirs to
        translate."""
        exported = {
            source
            for _module, _type, name, res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, ["payment_btcpay_coins"])
            )
            if source and source.strip() and not self._defined_elsewhere(name, res_id)
        }
        self.assertTrue(exported)
        pot = PoFileReader(
            file_path("payment_btcpay_coins/i18n/payment_btcpay_coins.pot")
        ).pofile
        own = {entry.msgid for entry in pot if entry.msgid.strip()}
        self.assertTrue(own)
        po = PoFileReader(file_path("payment_btcpay_coins/i18n/es.po")).pofile
        translated = {
            entry.msgid
            for entry in po
            if entry.msgstr.strip() and "fuzzy" not in entry.flags
        }
        self.assertFalse(sorted((exported | own) - translated))

    def test_spanish_labels(self):
        """R46, R51: statuses, review kinds and states read in Spanish."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_coins"], ["es_DO"], overwrite=True
        )
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        Review = env["payment.btcpay.review"]
        kinds = dict(Review._fields["kind"]._description_selection(env))
        self.assertEqual(
            kinds,
            {
                "underpaid": "Pago incompleto",
                "late": "Pago tardío",
                "overpaid": "Pago en exceso",
                "marked": "Marcada a mano en BTCPay",
                "unconfirmed": "Pago no confirmado",
                "reversed": "Cambiada después de confirmarse",
                "document_closed": "Documento cerrado o ya pagado",
                "orphan": "Pago sin pedido abierto",
            },
        )
        states = dict(Review._fields["state"]._description_selection(env))
        self.assertEqual(
            states,
            {
                "open": "Por revisar",
                "credited": "Acreditado",
                "refunding": "En devolución",
                "closed": "Cerrado",
            },
        )
        Tx = env["payment.transaction"]
        self.assertEqual(
            dict(Tx._fields["btcpay_invoice_status"]._description_selection(env)),
            {
                "New": "Nueva",
                "Processing": "Pagada, confirmando",
                "Settled": "Liquidada",
                "Expired": "Vencida",
                "Invalid": "Inválida",
            },
        )
        self.assertEqual(
            dict(Tx._fields["btcpay_additional_status"]._description_selection(env)),
            {
                "None": "Ninguno",
                "PaidPartial": "Pago incompleto",
                "PaidOver": "Pago en exceso",
                "PaidLate": "Pago tardío",
                "Marked": "Marcada a mano",
                "Invalid": "Inválida",
            },
        )
        menu = env.ref("payment_btcpay_coins.menu_payment_btcpay_review")
        self.assertEqual(menu.name, "Revisiones de pagos en cripto")
