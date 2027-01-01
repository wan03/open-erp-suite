# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestSpanish(TransactionCase):
    """Issue #239: every user-visible string has a Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["base_time_parameter"], ["es_DO"], overwrite=True
        )

    def test_es_po_complete(self):
        """Every term of the template has a Spanish translation, none fuzzy."""
        po = PoFileReader(file_path("base_time_parameter/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("base_time_parameter/i18n/base_time_parameter.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_es_labels_and_error(self):
        """The screens and the missing-value error read in Spanish."""
        Parameter = self.env["base.time.parameter"].with_context(lang="es_DO")
        fields = Parameter.fields_get(["version_ids", "type"], ["string", "selection"])
        self.assertEqual(fields["version_ids"]["string"], "Versiones")
        self.assertIn(("float", "Número decimal"), fields["type"]["selection"])
        version_fields = Parameter.env["base.time.parameter.version"].fields_get(
            ["date_from"], ["string"]
        )
        self.assertEqual(version_fields["date_from"]["string"], "Vigente desde")
        with self.assertRaisesRegex(UserError, "no tiene valor el 2026-03-01"):
            Parameter._get_from_model_code_date("res.partner", "NADA", date(2026, 3, 1))
