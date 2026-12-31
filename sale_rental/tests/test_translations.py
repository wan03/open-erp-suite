# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import RentalFlowCommon


@tagged("post_install", "-at_install")
class TestTranslations(RentalFlowCommon):
    """Every user-visible string has a Spanish translation, which es_DO
    uses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["sale_rental"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    def test_es_po_complete(self):
        """Every term of the module's template has a Spanish translation in
        es.po, none fuzzy."""
        po = PoFileReader(file_path("sale_rental/i18n/es.po")).pofile
        pot = PoFileReader(file_path("sale_rental/i18n/sale_rental.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertFalse({entry.msgid for entry in pot} - {entry.msgid for entry in po})

    def test_split_rental_terms(self):
        """#260-4: the quantities and transfers of a rental are in
        Spanish."""
        descriptions = self.env_es["sale.rental"].fields_get(
            [
                "qty_delivered",
                "qty_to_deliver",
                "qty_returned",
                "qty_sold",
                "qty_scrapped",
                "qty_with_customer",
                "out_picking_ids",
                "in_picking_ids",
                "sell_picking_ids",
            ],
            ["string"],
        )
        self.assertEqual(
            {name: values["string"] for name, values in descriptions.items()},
            {
                "qty_delivered": "Entregado",
                "qty_to_deliver": "Por entregar",
                "qty_returned": "Devuelto",
                "qty_sold": "Vendido",
                "qty_scrapped": "Desechado",
                "qty_with_customer": "En manos del cliente",
                "out_picking_ids": "Entregas",
                "in_picking_ids": "Devoluciones",
                "sell_picking_ids": "Entregas de la venta",
            },
        )
        arch = self.env_es["sale.rental"].get_view(view_type="form")["arch"]
        self.assertIn("Entrega", arch)
        self.assertIn("Devolución", arch)

    def test_sell_refusal_in_spanish(self):
        """#260-1: the refusal to sell a rental that is back in is in
        Spanish."""
        order, rental = self._confirmed_rental(rental_qty=1)
        self._deliver(order, 1)
        self._return(order, 1)
        sale = self._sell_order(rental).with_env(self.env_es)
        with self.assertRaisesRegex(UserError, "ninguno de sus artículos"):
            sale.action_confirm()

    def test_sell_quantity_refusal_in_spanish(self):
        """#279-1: the refusal to sell more items than the customer still has
        is in Spanish."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        with self.assertRaisesRegex(UserError, "siguen en manos del cliente"):
            self._sell_order(rental.with_env(self.env_es), qty=2)
