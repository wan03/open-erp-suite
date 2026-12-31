# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #92 item 7: Spanish covers every user-visible string."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "website_sale_resource_booking"


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def test_es_po_complete(self):
        """Every term of the module's template has a Spanish translation in
        es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_route_messages_in_spanish(self):
        """The messages of the shop routes are in the template, and translated
        when the module's Spanish terms are loaded."""
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        messages = {
            "Booking has expired",
            "Please give the attendee's name.",
            "Please give a valid email for the attendee.",
            "This time is not free. Choose another one.",
        }
        self.assertLessEqual(messages, {entry.msgid for entry in pot})
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_ES"], overwrite=True
        )
        env = self.env(context=dict(self.env.context, lang="es_ES"))
        self.assertEqual(
            env._("This time is not free. Choose another one."),
            "Esta hora no está libre. Elija otra.",
        )
