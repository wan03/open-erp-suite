# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R6, T27: Spanish for every user-visible string of the module."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import EcfRentalCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTranslations(EcfRentalCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_419")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_rental"], ["es_419"], overwrite=True
        )

    def test_t27_es_po_complete(self):
        """T27 (R6): every term of the module's POT has a Spanish translation
        in es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("l10n_do_ecf_rental/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("l10n_do_ecf_rental/i18n/l10n_do_ecf_rental.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_t27_r125_sources_in_spanish(self):
        """T27, R125: the Dominican sources in Spanish."""
        sources = (
            self.env["res.company"]
            .with_context(lang="es_419")
            ._l10n_do_ecf_rental_legal_sources()
        )
        self.assertTrue(sources["deposit"].startswith("República Dominicana:"))
        self.assertIn("por verificar", sources["late"])
        field = (
            self.env["rental.deposit.settle.wizard"]
            .with_context(lang="es_419")
            .fields_get(["l10n_do_ecf_late_message"])["l10n_do_ecf_late_message"]
        )
        self.assertEqual(field["string"], "Factura del depósito con más de 30 días")
