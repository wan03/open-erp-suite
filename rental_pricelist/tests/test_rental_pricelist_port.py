# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests added by the 19.0 port (issue #87).

sale_rental, rental_base and rental_pricelist are all installed here. A sale
that has nothing to do with rentals must behave as without them: same order
reference, type, products, prices, delivery and delivered quantities.
"""

from lxml import etree

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.sale_rental.tests.common import order_lines_as_cards_view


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
        """A sale entered in the order form, in Odoo's own product field of
        the editable order-line list (maintainer review, round 2, points 1
        and 2)."""
        order_form = Form(self.env["sale.order"])
        order_form.partner_id = self.customer
        with order_form.order_line.new() as line:
            line.product_id = self.chair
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


@tagged("post_install", "-at_install")
class TestRentalOrderLines(BaseCommon):
    """Maintainer review, round 2: order lines entered through the order form,
    as the web client does (points 1, 2, 4 and 5)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env["res.company"].create({"name": "Andamios Ficticios"})
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=cls.company.ids)
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.warehouse.rental_allowed = True
        cls.rental_type = cls.env.ref("rental_base.rental_sale_type")
        cls.normal_type = cls.env["sale.order.type"].create(
            {"name": "Venta de mostrador"}
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Constructora Ficticia", "company_id": cls.company.id}
        )
        cls.scaffold = cls.env["product.product"].create(
            {
                "name": "Andamio de prueba",
                "type": "consu",
                "is_storable": True,
                "rental": True,
                "rental_of_day": True,
                "rental_price_day": 20.0,
                "company_id": cls.company.id,
            }
        )
        cls.crane = cls.env["product.product"].create(
            {
                "name": "Grúa de prueba",
                "type": "consu",
                "is_storable": True,
                "rental": True,
                "rental_of_month": True,
                "rental_price_month": 400.0,
                "company_id": cls.company.id,
            }
        )
        cls.chair = cls.env["product.product"].create(
            {
                "name": "Silla de prueba",
                "type": "consu",
                "list_price": 120.0,
                "company_id": cls.company.id,
            }
        )
        for product in cls.scaffold | cls.crane:
            cls.env["stock.quant"].with_context(inventory_mode=True).create(
                {
                    "product_id": product.id,
                    "inventory_quantity": 5,
                    "location_id": cls.warehouse.rental_in_location_id.id,
                }
            ).action_apply_inventory()

    def _order_form(self, order_type=None, view=None):
        order_type = order_type or self.normal_type
        order_model = self.env["sale.order"].with_context(default_type_id=order_type.id)
        order_form = Form(order_model, view=view)
        order_form.partner_id = self.customer
        return order_form

    def _enter_rental_line(self, line, product=None):
        line.display_product_id = product or self.scaffold
        line.rental_qty = 2
        line.start_date = fields.Date.to_date("2026-06-01")
        line.end_date = fields.Date.to_date("2026-06-05")

    def _check_rental_line(self, order):
        line = order.order_line
        self.assertTrue(order.is_rental_order)
        self.assertTrue(line.rental)
        self.assertEqual(line.rental_type, "new_rental")
        self.assertEqual(line.display_product_id, self.scaffold)
        self.assertEqual(line.product_id, self.scaffold.product_rental_day_id)
        self.assertEqual(line.product_uom_id, self.env.ref("uom.product_uom_day"))
        self.assertEqual(line.rental_qty, 2)
        self.assertEqual(line.product_uom_qty, 10)
        self.assertEqual(line.price_unit, 20.0)
        order.action_confirm()
        rental = self.env["sale.rental"].search([("start_order_line_id", "=", line.id)])
        self.assertEqual(rental.rented_product_id, self.scaffold)
        out_move = line.move_ids.filtered(lambda m: m.product_id == self.scaffold)
        self.assertEqual(out_move.product_uom_qty, 2)
        self.assertEqual(
            out_move.location_dest_id, self.warehouse.rental_out_location_id
        )

    def test_rental_line_from_the_list(self):
        """Point 1: a rental line is entered in the editable order-line list
        and saved with its rental fields."""
        order_form = self._order_form(self.rental_type)
        with order_form.order_line.new() as line:
            self._enter_rental_line(line)
        self._check_rental_line(order_form.save())

    def test_rental_line_from_the_line_form(self):
        """Point 1: a rental line is entered in the line form, which the web
        client uses when the order lines are shown as cards (small screens)."""
        cards_view = order_lines_as_cards_view(self.env)
        order_form = self._order_form(self.rental_type, view=cards_view)
        with order_form.order_line.new() as line:
            self._enter_rental_line(line)
            self.assertEqual(line.order_type, "rental")
        self._check_rental_line(order_form.save())

    def test_product_fields_of_ordinary_orders(self):
        """Bug, point 2: rental_pricelist replaced Odoo's product fields of
        every order with its own "Rental Product". Other orders keep Odoo's
        fields; rental orders keep the rental product."""
        view = self.env.ref("sale.view_order_form")
        arch = self.env["sale.order"].get_views([(view.id, "form")])["views"]["form"][
            "arch"
        ]
        order_lines = etree.fromstring(arch).xpath("//field[@name='order_line']")[0]
        [list_column] = order_lines.xpath("list/field[@name='display_product_id']")
        self.assertEqual(
            list_column.get("column_invisible"), "not parent.is_rental_order"
        )
        [form_field] = order_lines.xpath("form//field[@name='display_product_id']")
        self.assertEqual(form_field.get("invisible"), "not parent.is_rental_order")
        for product_field in order_lines.xpath(
            "list/field[@name='product_id'] | form//field[@name='product_id']"
        ):
            self.assertEqual(product_field.get("invisible"), "parent.is_rental_order")
        order_form = self._order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.chair
        order = order_form.save()
        self.assertFalse(order.is_rental_order)
        self.assertEqual(order.order_line.product_id, self.chair)
        self.assertFalse(order.order_line.rental)

        order_form = self._order_form(self.rental_type)
        with order_form.order_line.new() as line:
            with self.assertRaises(AssertionError):
                line.product_id = self.chair
            line.display_product_id = self.chair
        order = order_form.save()
        self.assertEqual(order.order_line.product_id, self.chair)
        self.assertFalse(order.order_line.rental)

    def test_other_rental_type(self):
        """Bug, point 5: the line onchanges only knew the module's own rental
        type, so lines of an order of another type marked as a rental type
        were not rentals."""
        events = self.env["sale.order.type"].create(
            {"name": "Alquiler para eventos", "is_rental_type": True}
        )
        order_form = self._order_form(events)
        with order_form.order_line.new() as line:
            self._enter_rental_line(line)
        order = order_form.save()
        self.assertEqual(order.type_id, events)
        self._check_rental_line(order)

    def test_lines_without_the_module_rental_type(self):
        """Bug, point 5: once the module's rental type was deleted, every
        change of an order line failed."""
        events = self.env["sale.order.type"].create(
            {"name": "Alquiler para eventos", "is_rental_type": True}
        )
        self.rental_type.unlink()
        order_form = self._order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.chair
        self.assertEqual(order_form.save().order_line.product_id, self.chair)
        order_form = self._order_form(events)
        with order_form.order_line.new() as line:
            self._enter_rental_line(line)
        self._check_rental_line(order_form.save())

    def test_short_monthly_rental_is_charged(self):
        """Bug, point 4: a rental of 14 days in months counted 0 months, so the
        line's quantity and price were 0. At least one month is charged."""
        order_form = self._order_form(self.rental_type)
        with order_form.order_line.new() as line:
            line.display_product_id = self.crane
            line.start_date = fields.Date.to_date("2026-06-01")
            line.end_date = fields.Date.to_date("2026-06-14")
        order = order_form.save()
        line = order.order_line
        self.assertEqual(line.product_id, self.crane.product_rental_month_id)
        self.assertEqual(line.rental_qty, 1)
        self.assertEqual(line.number_of_time_unit, 1)
        self.assertEqual(line.product_uom_qty, 1)
        self.assertEqual(line.price_unit, 400.0)
        self.assertEqual(line.price_subtotal, 400.0)

    def _delivered_rental(self):
        """A rental of two items for five days, already at the customer's."""
        order_form = self._order_form(self.rental_type)
        with order_form.order_line.new() as line:
            self._enter_rental_line(line)
        order = order_form.save()
        order.action_confirm()
        picking = order.picking_ids
        picking.action_assign()
        picking.move_ids.write({"quantity": 2, "picked": True})
        picking.button_validate()
        rental = self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        self.assertEqual(rental.state, "out")
        return rental

    def test_extend_a_rental_from_the_list(self):
        """Desktop users edit order lines in the list only: a rental can be
        extended there."""
        rental = self._delivered_rental()
        order_form = self._order_form(self.rental_type)
        with order_form.order_line.new() as line:
            line.display_product_id = self.scaffold
            line.rental_type = "rental_extension"
            line.extension_rental_id = rental
            self.assertEqual(line.rental_qty, 2)
            line.end_date = fields.Date.to_date("2026-06-08")
        order = order_form.save()
        self.assertEqual(
            order.order_line.start_date, fields.Date.to_date("2026-06-06")
        )
        self.assertEqual(order.order_line.product_uom_qty, 6)
        order.action_confirm()
        self.assertEqual(rental.end_date, fields.Date.to_date("2026-06-08"))
        self.assertEqual(
            rental.in_move_id.date.date(), fields.Date.to_date("2026-06-08")
        )

    def test_sell_a_rented_item_from_the_list(self):
        """Bug: rental_pricelist never offered "Rental to Sell", so an item the
        customer has rented could not be sold to them."""
        rental = self._delivered_rental()
        return_move = rental.in_move_id
        order_form = self._order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.scaffold
            line.sell_rental_id = rental
            self.assertEqual(line.product_uom_qty, 2)
        order = order_form.save()
        self.assertFalse(order.order_line.rental)
        self.assertEqual(order.order_line.product_id, self.scaffold)
        order.action_confirm()
        self.assertEqual(return_move.state, "cancel")
        self.assertEqual(
            order.picking_ids.location_id, self.warehouse.rental_out_location_id
        )

    def test_product_without_rentals_cannot_be_sold_from_a_rental(self):
        order_form = self._order_form()
        with order_form.order_line.new() as line:
            line.product_id = self.scaffold
            line.product_id = self.chair
            with self.assertRaises(AssertionError):
                line.sell_rental_id = self.env["sale.rental"]
        self.assertFalse(order_form.save().order_line.can_sell_rental)
