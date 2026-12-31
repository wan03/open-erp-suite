# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests added by the 19.0 port (issue #87).

sale_rental, rental_base and rental_pricelist are all installed here. A sale
that has nothing to do with rentals must behave as without them: same order
reference, type, products, prices, delivery and delivered quantities.
"""

from odoo import Command
from odoo.tests import Form, tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestNormalSale(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env["res.company"].create({"name": "Ventas Ficticias"})
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=cls.company.ids)
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Comprador Ficticio", "company_id": cls.company.id}
        )
        cls.chair = cls.env["product.product"].create(
            {
                "name": "Silla de prueba",
                "type": "consu",
                "is_storable": True,
                "list_price": 120.0,
                "taxes_id": [Command.clear()],
                "company_id": cls.company.id,
            }
        )
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": cls.chair.id,
                "inventory_quantity": 10,
                "location_id": cls.warehouse.lot_stock_id.id,
            }
        ).action_apply_inventory()

    def _check_normal_sale(self, order):
        line = order.order_line
        self.assertFalse(order.is_rental_order)
        self.assertNotEqual(order.type_id, self.env.ref("rental_base.rental_sale_type"))
        self.assertFalse(order.name.startswith("RO"))
        self.assertFalse(line.rental)
        self.assertFalse(line.rental_type)
        self.assertEqual(line.product_id, self.chair)
        self.assertEqual(line.display_product_id, self.chair)
        self.assertEqual(line.product_uom_id, self.chair.uom_id)
        self.assertEqual(line.price_unit, 120.0)
        self.assertEqual(order.amount_total, 360.0)

        order.action_confirm()
        self.assertEqual(order.warehouse_id, self.warehouse)
        picking = order.picking_ids
        self.assertEqual(len(picking), 1)
        self.assertEqual(picking.location_id, self.warehouse.lot_stock_id)
        self.assertEqual(
            picking.location_dest_id, self.env.ref("stock.stock_location_customers")
        )
        self.assertEqual(picking.move_ids.product_id, self.chair)
        self.assertEqual(picking.move_ids.product_uom_qty, 3)
        picking.action_assign()
        picking.move_ids.write({"quantity": 3, "picked": True})
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(line.qty_delivered, 3)
        self.assertEqual(len(order.picking_ids), 1, "no return is planned")
        self.assertEqual(self.chair.with_company(self.company).qty_available, 7)
        self.assertFalse(
            self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        )

    def test_normal_sale_and_delivery(self):
        """A sale created from code (as other modules and imports do)."""
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create({"product_id": self.chair.id, "product_uom_qty": 3})
                ],
            }
        )
        self._check_normal_sale(order)

    def test_normal_sale_from_the_order_form(self):
        """A sale entered in the order form, whose lines show the product in
        rental_pricelist's product field."""
        order_form = Form(self.env["sale.order"])
        order_form.partner_id = self.customer
        with order_form.order_line.new() as line:
            line.display_product_id = self.chair
            line.product_uom_qty = 3
        order = order_form.save()
        self._check_normal_sale(order)


@tagged("post_install", "-at_install")
class TestRentalPricelistPort(BaseCommon):
    def test_create_several_products_at_once(self):
        """Bug: when several products were created in one call, the rental
        options of one of them were applied to all of them, so a product that
        is not rented got rental services."""
        rented, sold = self.env["product.product"].create(
            [
                {
                    "name": "Andamio de prueba",
                    "type": "consu",
                    "rental": True,
                    "rental_of_day": True,
                    "rental_price_day": 15.0,
                },
                {"name": "Tornillo de prueba", "type": "consu"},
            ]
        )
        self.assertTrue(rented.product_rental_day_id)
        self.assertEqual(rented.rental_price_day, 15.0)
        self.assertFalse(sold.product_rental_day_id)
        self.assertFalse(sold.rental_service_ids)

    def test_line_without_display_product(self):
        """Bug: lines created without rental_pricelist's product field (by
        code, down payments, other modules) had it empty, although the order
        form requires it, so the order could not be saved from the form."""
        product = self.env["product.product"].create(
            {"name": "Mesa de prueba", "type": "consu", "list_price": 50.0}
        )
        partner = self.env["res.partner"].create({"name": "Cliente Ficticio"})
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [Command.create({"product_id": product.id})],
            }
        )
        self.assertEqual(order.order_line.display_product_id, product)
        order_form = Form(order)
        order_form.note = "Revisado"
        order_form.save()

    def test_default_pricelist_of_the_current_company(self):
        """Bug: the pricelist that holds a product's bulk rental prices was
        the first pricelist of any company, so with several companies it
        could belong to a company other than the current one."""
        pricelists = self.env["product.pricelist"]
        other_company = self.env["res.company"].create({"name": "Otra Ficticia"})
        current_company = self.env["res.company"].create({"name": "Actual Ficticia"})
        pricelists.create(
            {"name": "Tarifa ajena", "sequence": 0, "company_id": other_company.id}
        )
        pricelists.create(
            {"name": "Tarifa propia", "sequence": 1, "company_id": current_company.id}
        )
        product = (
            self.env["product.product"]
            .with_company(current_company)
            .create({"name": "Carpa de prueba", "type": "consu"})
        )
        self.assertTrue(product.def_pricelist_id)
        # Shared (no company) or of the current company.
        self.assertFalse(product.def_pricelist_id.company_id - current_company)
