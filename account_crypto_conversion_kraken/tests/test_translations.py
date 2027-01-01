# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string of the module has a Spanish translation,
with the wording the spec gives; R72 and R73: the Spanish setup help."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import KrakenCommon

MODULE = "account_crypto_conversion_kraken"


@tagged("post_install", "-at_install")
class TestTranslations(KrakenCommon):
    def test_es_po_complete(self):
        """R4: every term of the POT is translated in es.po, none fuzzy, and
        both files have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def label(self, model, field):
        return self.env[model]._fields[field].get_description(self.env)["string"]

    def selection(self, model, field):
        return dict(self.env[model]._fields[field]._description_selection(self.env))

    def test_r4_spec_wording(self):
        """R4, R71, R72: the connector's label, the market screen and the
        messages of section H.5 in Spanish."""
        self.assertEqual(
            self.selection("account.crypto.exchange.account", "connector")["kraken"],
            "Kraken",
        )
        self.assertEqual(
            self.selection("account.crypto.kraken.market", "status"),
            {"online": "En línea", "limited": "Limitado", "offline": "Fuera de línea"},
        )
        self.assertEqual(
            self.label("account.crypto.exchange.account", "kraken_market_ids"),
            "Mercados de Kraken",
        )
        self.assertEqual(
            self.label("account.crypto.place", "kraken_asset"), "Activo en Kraken"
        )
        self.assertEqual(
            self.label("account.crypto.kraken.market", "min_quantity"),
            "Cantidad mínima",
        )
        self.assertEqual(
            self.env._("Kraken does not offer %(coin)s/%(target)s for this account."),
            "Kraken no ofrece %(coin)s/%(target)s para esta cuenta.",
        )
        self.assertEqual(
            self.env._("Recommended: limit the key to the server's IP address."),
            "Recomendado: limite la clave a la IP del servidor.",
        )

    def test_r72_r73_setup_help(self):
        """R72, R73: CONFIGURE.md, in Spanish, names where Kraken serves, the
        permissions the key needs and those it must never have."""
        with open(file_path(f"{MODULE}/readme/CONFIGURE.md"), encoding="utf-8") as f:
            text = f.read()
        for words in (
            "Maine",
            "Nueva York",
            "XMR",
            "Espacio Económico Europeo",
            "Reino Unido",
            "Canadá",
            "Australia",
            "Emiratos Árabes Unidos",
            "2026-12-31",
            "Funds permissions – Query",
            "Query open orders & trades",
            "Query closed orders & trades",
            "Create & modify orders",
            "Query ledger entries",
            "Withdraw",
            "Deposit",
            "Earn",
            "Add withdrawal addresses",
            "Update withdrawal addresses",
            "IP",
            "dos factores",
            "Actualizar mercados",
            "Verificar permisos",
        ):
            self.assertIn(words, text)
