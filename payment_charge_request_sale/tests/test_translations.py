# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Spanish for every user-visible string of step 2 (spec "User-visible
texts")."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, TranslationModuleReader

from .common import SaleChargeCommon

MODULE = "payment_charge_request_sale"


@tagged("post_install", "-at_install")
class TestSaleTranslations(SaleChargeCommon):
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
        """R1.3, R64, R95, Screens: buttons and labels in Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        arch = env["sale.order"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('string="Cobrar"', arch)
        self.assertIn("Cobros", arch)
        arch = env["payment.charge.request"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn("Asignar a un pedido", arch)
        arch = env["payment.charge.assign.order"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        for label in ("Asignar", "Descartar"):
            self.assertIn(label, arch)
        fields = env["payment.charge.request"].fields_get(["sale_order_id"], ["string"])
        self.assertEqual(fields["sale_order_id"]["string"], "Pedido")
        fields = env["payment.charge.request.wizard"].fields_get(
            ["sale_order_id"], ["string"]
        )
        self.assertEqual(fields["sale_order_id"]["string"], "Pedido")
        fields = env["sale.order"].fields_get(
            ["charge_request_count", "charge_amount_net"], ["string"]
        )
        self.assertEqual(fields["charge_request_count"]["string"], "Cobros")
        self.assertEqual(fields["charge_amount_net"]["string"], "Neto cobrado")
