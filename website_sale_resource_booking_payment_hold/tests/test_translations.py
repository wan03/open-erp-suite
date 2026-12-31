# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 1 of the spec: every user-visible string has a Spanish
translation, and the texts the spec quotes are the ones shipped."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import MODULE


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_ES"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the module's template has a Spanish translation in
        es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_r105_label_es(self):
        """R105: the setting's label is the spec's Spanish text."""
        description = (
            self.env["payment.provider"]
            .with_context(lang="es_ES")
            .fields_get(["booking_hold_hours"], ["string"])
        )
        self.assertEqual(
            description["booking_hold_hours"]["string"],
            "Mantener reservas mientras se confirma el pago (horas)",
        )

    def test_r109_notice_es(self):
        """R109: the notice for staff is the spec's Spanish text."""
        order = self.env["sale.order"]
        self.assertEqual(
            order.with_context(lang="es_ES")._booking_hold_released_text(
                "Fictional booking"
            ),
            "El pago llegó, pero la reserva Fictional booking ya se había "
            "liberado. Reprograme la cita con el cliente o devuélvale el pago.",
        )
