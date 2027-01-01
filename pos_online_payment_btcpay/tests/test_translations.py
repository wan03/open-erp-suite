# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every user-visible string of the module has a Spanish translation (spec
section 1)."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, TranslationModuleReader

MODULE = "pos_online_payment_btcpay"


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def _entries(self, name):
        return PoFileReader(file_path(f"{MODULE}/i18n/{name}")).pofile

    def test_every_term_in_spanish(self):
        """Every term of the module's own template (`.pot`) has a non-empty,
        non-fuzzy Spanish translation in `es.po`."""
        terms = {entry.msgid for entry in self._entries(f"{MODULE}.pot")}
        self.assertTrue(terms)
        translated = {
            entry.msgid
            for entry in self._entries("es.po")
            if entry.msgstr.strip() and "fuzzy" not in entry.flags
        }
        self.assertFalse(sorted(terms - translated))

    def test_template_has_the_code_strings(self):
        """The `.pot` holds every text of the module's Python and JavaScript
        code (R111, R112, R114-R116), so a text added to the code without a
        translation fails the test above. Model and view terms are not
        compared: other installed modules add fields to the inherited
        models."""
        terms = {entry.msgid for entry in self._entries(f"{MODULE}.pot")}
        code = {
            source
            for _module, kind, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, [MODULE])
            )
            if kind == "code" and source and source.strip()
        }
        self.assertTrue(code)
        self.assertFalse(sorted(code - terms))
