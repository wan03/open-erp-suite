# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Browser tours with sale_rental, rental_base and rental_pricelist installed
(maintainer review of issue #87, round 2, point 3)."""

from odoo import Command, fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestRentalTours(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.uom_day = cls.env.ref("uom.product_uom_day")

    def test_ordinary_order_with_product_configurator(self):
        """An ordinary order: a product with two variants is chosen in the
        editable order-line list, through the product configurator."""
        customer = self.env["res.partner"].create(
            {"name": "Comprador Ficticio de Tour"}
        )
        color = self.env["product.attribute"].create(
            {
                "name": "Color de prueba",
                "create_variant": "always",
                "value_ids": [
                    Command.create({"name": "Rojo de prueba"}),
                    Command.create({"name": "Azul de prueba"}),
                ],
            }
        )
        sweater = self.env["product.template"].create(
            {
                "name": "Sudadera de prueba",
                "type": "consu",
                "list_price": 30.0,
                "attribute_line_ids": [
                    Command.create(
                        {
                            "attribute_id": color.id,
                            "value_ids": [Command.set(color.value_ids.ids)],
                        }
                    )
                ],
            }
        )
        self.assertEqual(len(sweater.product_variant_ids), 2)
        # A price of its own: the tour waits for it before confirming
        sweater.attribute_line_ids.product_template_value_ids.filtered(
            lambda value: value.name == "Azul de prueba"
        ).price_extra = 5.0
        blue = sweater.product_variant_ids.filtered(
            lambda variant: variant.product_template_attribute_value_ids.name
            == "Azul de prueba"
        )
        self.start_tour("/odoo", "rental_pricelist_ordinary_order_tour", login="admin")
        order = self.env["sale.order"].search([("partner_id", "=", customer.id)])
        self.assertEqual(len(order), 1)
        self.assertFalse(order.is_rental_order)
        self.assertEqual(order.order_line.product_id, blue)
        self.assertFalse(order.order_line.rental)
        self.assertEqual(order.order_line.display_product_id, blue)

    def test_rental_order(self):
        """A rental order entered through the interface, up to its
        confirmation."""
        warehouse = self.env.ref("stock.warehouse0")
        warehouse.rental_allowed = True
        customer = self.env["res.partner"].create(
            {"name": "Constructora Ficticia de Tour"}
        )
        scaffold = self.env["product.product"].create(
            {
                "name": "Andamio de tour",
                "default_code": "TOUR-AND",
                "type": "consu",
                "is_storable": True,
                "rental": True,
                "rental_of_day": True,
                "rental_price_day": 20.0,
            }
        )
        self.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": scaffold.id,
                "inventory_quantity": 5,
                "location_id": warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()
        self.start_tour(
            "/odoo/rental_quotations",
            "rental_pricelist_rental_order_tour",
            login="admin",
        )
        order = self.env["sale.order"].search([("partner_id", "=", customer.id)])
        self.assertEqual(len(order), 1)
        self.assertTrue(order.is_rental_order)
        self.assertEqual(order.state, "sale")
        line = order.order_line
        self.assertTrue(line.rental)
        self.assertEqual(line.rental_type, "new_rental")
        self.assertEqual(line.display_product_id, scaffold)
        self.assertEqual(line.product_id, scaffold.product_rental_day_id)
        self.assertEqual(line.product_uom_id, self.uom_day)
        self.assertEqual(line.rental_qty, 2)
        self.assertEqual(line.start_date, fields.Date.to_date("2027-06-01"))
        self.assertEqual(line.end_date, fields.Date.to_date("2027-06-05"))
        self.assertEqual(line.product_uom_qty, 10)
        rental = self.env["sale.rental"].search([("start_order_line_id", "=", line.id)])
        self.assertEqual(rental.rented_product_id, scaffold)
        out_move = line.move_ids.filtered(lambda move: move.product_id == scaffold)
        self.assertEqual(out_move.product_uom_qty, 2)
        self.assertEqual(out_move.location_dest_id, warehouse.rental_out_location_id)
