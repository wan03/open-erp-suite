# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Spanish for every user-visible string (spec section 1). The module adds no
text of its own: the shop's confirmation page shows the messages of
`payment_btcpay_coins` (checked in Spanish by ``test_shop``). This test keeps
it so: any new term must come with its .pot entry and its Spanish."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, TranslationModuleReader

MODULE = "website_sale_payment_btcpay"


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def _po_entries(self, name):
        return PoFileReader(file_path(f"{MODULE}/i18n/{name}")).pofile

    def test_every_term_in_spanish(self):
        """Every term of the module's own .pot has a non-empty, non-fuzzy
        Spanish translation in es.po."""
        template = {entry.msgid for entry in self._po_entries(f"{MODULE}.pot")}
        translated = {
            entry.msgid
            for entry in self._po_entries("es.po")
            if entry.msgstr.strip() and "fuzzy" not in entry.flags
        }
        self.assertFalse(sorted(template - translated))

    def test_pot_is_complete(self):
        """The .pot holds every term of the module's own code and views (terms
        that other installed modules add to inherited models are not ours)."""
        exported = {
            source
            for _module, kind, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, [MODULE])
            )
            if source and source.strip() and kind in ("code", "model_terms")
        }
        template = {entry.msgid for entry in self._po_entries(f"{MODULE}.pot")}
        self.assertFalse(sorted(exported - template))
