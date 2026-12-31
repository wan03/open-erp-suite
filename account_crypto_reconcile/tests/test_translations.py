# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string has a Spanish translation, with the
wording the spec gives for section J."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestTranslations(CryptoReconcileCommon):
    def test_es_po_complete(self):
        """R4: every term of the POT is translated in es.po, none fuzzy, and
        both files have the same terms."""
        po = PoFileReader(file_path("account_crypto_reconcile/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("account_crypto_reconcile/i18n/account_crypto_reconcile.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def selection(self, model, field):
        return dict(self.env[model]._fields[field]._description_selection(self.env))

    def test_r4_spec_wording(self):
        """R4, R80, R81, R83, R85: the Spanish labels of section J."""
        self.assertEqual(
            self.selection("account.crypto.statement", "state"),
            {"draft": "Borrador", "done": "Conciliado"},
        )
        self.assertEqual(
            self.selection("account.crypto.statement.line", "match_state"),
            {
                "matched": "Conciliado",
                "suggested": "Sugerido",
                "quantity_differs": "Cantidad diferente",
                "missing_in_books": "Falta en libros",
                "explained": "Explicado",
            },
        )
        self.assertEqual(
            set(self.selection("account.crypto.statement", "source")),
            {"btcpay", "binance_pay", "exchange", "file"},
        )
        self.assertEqual(
            set(self.selection("account.crypto.statement.line", "kind")),
            {"receipt", "deposit", "withdrawal", "trade", "fee", "transfer", "other"},
        )
        menu = self.env.ref("account_crypto_reconcile.menu_crypto_statement")
        self.assertEqual(
            menu.with_context(lang="es_DO").name, "Conciliación con la fuente"
        )
        arch = (
            self.env.ref("account_crypto_reconcile.account_crypto_statement_view_form")
            .with_context(lang="es_DO")
            .arch
        )
        for label in (
            "Obtener de la fuente",
            "Importar archivo",
            "Falta en la fuente",
            "Dinero",
            "Marcar como conciliado",
        ):
            self.assertIn(label, arch)
        arch = (
            self.env.ref(
                "account_crypto_reconcile.account_crypto_statement_line_view_list"
            )
            .with_context(lang="es_DO")
            .arch
        )
        for label in (
            "Crear movimiento",
            "Explicar",
            "Corregir",
            "Confirmar",
            "Rechazar",
        ):
            self.assertIn(label, arch)
