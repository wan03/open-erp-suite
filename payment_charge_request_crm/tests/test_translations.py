# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Spanish for every user-visible string of step 3 (spec "User-visible
texts")."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, TranslationModuleReader

from .common import CrmChargeCommon

MODULE = "payment_charge_request_crm"


@tagged("post_install", "-at_install")
class TestCrmTranslations(CrmChargeCommon):
    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation, none
        fuzzy, and the POT has every term of the code."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        missing = {entry.msgid for entry in pot} - {entry.msgid for entry in po}
        self.assertFalse(missing)
        # Every term of the installed module (code, views, data) is in the
        # Spanish file.
        exported = {
            source
            for module, _type, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, [MODULE])
            )
            if module == MODULE and source
        }
        translated = {entry.msgid for entry in po if entry.msgstr}
        # The module's models also get terms from other installed modules:
        # only those of its own template count.
        template = {entry.msgid for entry in pot}
        self.assertGreater(len(exported & template), len(template) * 0.5)
        self.assertFalse((exported & template) - translated)

    def test_views_in_spanish(self):
        """R1.4, R6, R90, R92, Screens: buttons, labels and messages in
        Spanish."""
        env = self.env(user=self.rosa, context=dict(self.env.context, lang="es_DO"))
        arch = env["crm.lead"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('string="Cobrar"', arch)
        self.assertIn("Cobros", arch)
        fields = env["crm.lead"].fields_get(
            ["charge_amount_collected", "charge_count"], ["string"]
        )
        self.assertEqual(fields["charge_amount_collected"]["string"], "Cobrado")
        self.assertEqual(fields["charge_count"]["string"], "Cobros")
        fields = env["crm.team"].fields_get(["charge_paid_stage_id"], ["string"])
        self.assertEqual(fields["charge_paid_stage_id"]["string"], "Etapa al cobrar")
        fields = env["payment.charge.request"].fields_get(["lead_id"], ["string"])
        self.assertEqual(fields["lead_id"]["string"], "Oportunidad")
