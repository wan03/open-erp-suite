# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests added by the 19.0 port (issue #87): bugs found in the vendored code,
access rights and multi-company behaviour."""

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import convert_file

from .common import RentalCommon


@tagged("post_install", "-at_install")
class TestRentalWarehouses(RentalCommon):
    def _rental_rules(self, warehouse, active=True):
        routes = self.env.ref("sale_rental.route_warehouse0_rental") | self.env.ref(
            "sale_rental.route_warehouse0_sell_rented_product"
        )
        return (
            self.env["stock.rule"]
            .with_context(active_test=False)
            .search(
                [
                    ("route_id", "in", routes.ids),
                    ("warehouse_id", "=", warehouse.id),
                    ("active", "=", active),
                ]
            )
        )

    def _second_warehouse(self, code):
        return self.env["stock.warehouse"].create(
            {"name": f"Almacén {code}", "code": code, "company_id": self.company.id}
        )

    def test_enable_creates_rules_and_locations(self):
        self.assertTrue(self.warehouse.rental_in_location_id)
        self.assertTrue(self.warehouse.rental_out_location_id)
        self.assertEqual(len(self._rental_rules(self.warehouse)), 3)

    def test_enable_again_does_not_duplicate_rules(self):
        """Bug: writing rental_allowed=True on a warehouse that already allows
        rentals (as the module's data file does on every update of the module)
        created a second set of rental rules."""
        self.warehouse.rental_allowed = True
        self.assertEqual(len(self._rental_rules(self.warehouse)), 3)

    def test_disable_keeps_other_warehouse_rules(self):
        """Bug: disabling rentals on one warehouse archived the rental rules of
        every warehouse of the company."""
        other = self._second_warehouse("ALQ2")
        other.rental_allowed = True
        self.warehouse.rental_allowed = False
        self.assertFalse(self._rental_rules(self.warehouse))
        self.assertEqual(len(self._rental_rules(other)), 3)
        self._set_rental_stock(other, self.tent, 2)
        order = self._rental_order(warehouse=other)
        order.action_confirm()
        out_move = self._rental_moves(order)
        self.assertEqual(out_move.location_id, other.rental_in_location_id)
        self.assertEqual(out_move.location_dest_id, other.rental_out_location_id)

    def test_enable_after_disable_on_other_warehouse(self):
        """Bug: enabling rentals on a warehouse reactivated the archived rules
        of another warehouse instead of creating its own."""
        self.warehouse.rental_allowed = False
        other = self._second_warehouse("ALQ3")
        other.rental_allowed = True
        self.assertFalse(self._rental_rules(self.warehouse))
        self.assertEqual(len(self._rental_rules(other)), 3)
        # Enabling the first warehouse again reactivates its own rules.
        self.warehouse.rental_allowed = True
        self.assertEqual(len(self._rental_rules(self.warehouse)), 3)
        self.assertFalse(self._rental_rules(self.warehouse, active=False))

    def test_enable_several_warehouses_at_once(self):
        """Bug: enabling rentals on several warehouses in one write failed."""
        first = self._second_warehouse("ALQ4")
        second = self._second_warehouse("ALQ5")
        (first | second).write({"rental_allowed": True})
        for warehouse in first | second:
            self.assertTrue(warehouse.rental_in_location_id)
            self.assertEqual(warehouse.rental_in_location_id.company_id, self.company)
            self.assertEqual(len(self._rental_rules(warehouse)), 3)


@tagged("post_install", "-at_install")
class TestRentalProcurement(RentalCommon):
    def test_quantity_change_does_not_deliver_twice(self):
        """Bug: changing the quantity of a confirmed rental line ran the rental
        procurement again for the whole rental quantity, so the items already
        on their way were delivered a second time. Only the extra quantity must
        be added."""
        self._set_rental_stock(self.warehouse, self.tent, 5)
        order = self._rental_order(rental_qty=2, days=3)
        order.action_confirm()
        self.assertEqual(sum(self._rental_moves(order).mapped("product_qty")), 2)
        order.order_line.write({"rental_qty": 3, "product_uom_qty": 9})
        self.assertEqual(sum(self._rental_moves(order).mapped("product_qty")), 3)
        self.assertEqual(len(order.picking_ids), 1)
        # A change of the price only does not touch the delivery.
        order.order_line.write({"price_unit": 30, "product_uom_qty": 9})
        self.assertEqual(sum(self._rental_moves(order).mapped("product_qty")), 3)


@tagged("post_install", "-at_install")
class TestRentalAccess(RentalCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        users = cls.env["res.users"].with_context(no_reset_password=True)
        common = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
        }
        cls.salesman = users.create(
            {
                "name": "Vendedor Ficticio",
                "login": "vendedor.alquiler@example.com",
                "group_ids": [
                    Command.set([cls.env.ref("sales_team.group_sale_salesman").id])
                ],
                **common,
            }
        )
        if "mrp.bom" in cls.env:
            # Confirming an order looks for kits. sale_mrp lets salespeople read
            # them; it installs itself with mrp, except where automatic
            # installation is off, as in CI.
            cls.salesman.group_ids += cls.env.ref("mrp.group_mrp_user")
        cls.stock_user = users.create(
            {
                "name": "Almacenista Ficticio",
                "login": "almacen.alquiler@example.com",
                "group_ids": [Command.set([cls.env.ref("stock.group_stock_user").id])],
                **common,
            }
        )
        cls._set_rental_stock(cls.warehouse, cls.tent, 5)

    def test_salesman_rents_and_stock_user_delivers(self):
        order = self._rental_order(user_id=self.salesman.id).with_user(self.salesman)
        order.action_confirm()
        rental = (
            self.env["sale.rental"]
            .with_user(self.salesman)
            .search([("start_order_id", "=", order.id)])
        )
        self.assertEqual(rental.state, "ordered")
        picking = order.sudo().picking_ids.with_user(self.stock_user)
        picking.action_assign()
        picking.move_ids.write({"quantity": 1, "picked": True})
        picking.button_validate()
        rental.invalidate_recordset()
        self.assertEqual(rental.state, "out")
        self.assertEqual(rental.with_user(self.stock_user).state, "out")
        self.assertTrue(rental.in_move_id)
        self.assertEqual(
            rental.in_move_id.location_id, self.warehouse.rental_out_location_id
        )

    def test_stock_user_cannot_change_rentals(self):
        self._rental_order().action_confirm()
        rental = self.env["sale.rental"].search(
            [("company_id", "=", self.company.id)], limit=1
        )
        with self.assertRaises(AccessError):
            rental.with_user(self.stock_user).unlink()
        with self.assertRaises(AccessError):
            self.env["create.rental.product"].with_user(self.salesman).check_access(
                "create"
            )

    def test_rentals_of_other_companies_are_hidden(self):
        order = self._rental_order()
        order.action_confirm()
        other_company = self.env["res.company"].create(
            {"name": "Otra Empresa Ficticia"}
        )
        outsider = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Vendedor de otra empresa",
                    "login": "otra.empresa@example.com",
                    "company_id": other_company.id,
                    "company_ids": [Command.set(other_company.ids)],
                    "group_ids": [
                        Command.set([self.env.ref("sales_team.group_sale_manager").id])
                    ],
                }
            )
        )
        rentals = (
            self.env["sale.rental"]
            .with_user(outsider)
            .with_context(allowed_company_ids=other_company.ids)
        )
        self.assertFalse(rentals.search([("start_order_id", "=", order.id)]))
        self.assertTrue(
            rentals.sudo().search([("start_order_id", "=", order.id)]),
            "the rental exists, it is only hidden from the other company",
        )


@tagged("post_install", "-at_install")
class TestCreateRentalProduct(RentalCommon):
    def test_rental_service_for_product_without_category(self):
        """Since 19.0 a product may have no category; the wizard must still
        create its rental service."""
        bench = self.env["product.product"].create(
            {"name": "Banco plegable", "type": "consu", "is_storable": True}
        )
        self.assertFalse(bench.categ_id)
        wizard = (
            self.env["create.rental.product"]
            .with_context(active_model="product.product", active_id=bench.id)
            .create({"sale_price_per_day": 4.0})
        )
        wizard.create_rental_product()
        service = self.env["product.product"].search(
            [("rented_product_id", "=", bench.id)]
        )
        self.assertEqual(len(service), 1)
        self.assertEqual(service.type, "service")
        self.assertEqual(service.list_price, 4.0)
        self.assertEqual(service.uom_id, self.env.ref("uom.product_uom_day"))


@tagged("post_install", "-at_install")
class TestOrderLineList(RentalCommon):
    """Maintainer review, round 2, point 1: ordinary orders keep Odoo's
    editable order-line list."""

    def _order_line_list(self):
        view = self.env.ref("sale.view_order_form")
        arch = self.env["sale.order"].get_views([(view.id, "form")])["views"]["form"][
            "arch"
        ]
        [order_lines] = etree.fromstring(arch).xpath("//field[@name='order_line']/list")
        return order_lines

    def test_order_line_list_stays_editable(self):
        """Bug: sale_rental removed `editable` from the order-line list of
        every order, so ordinary sales lost inline entry and the product
        configurator."""
        order_lines = self._order_line_list()
        self.assertEqual(order_lines.get("editable"), "bottom")
        self.assertTrue(order_lines.xpath("field[@name='product_template_id']"))

    def test_order_line_list_has_rental_fields(self):
        """The fields a rental line needs to be saved from the list are in the
        list: the technical ones hidden, the rental quantity shown only on
        rental lines."""
        order_lines = self._order_line_list()
        for name in ("rental", "can_sell_rental"):
            [field] = order_lines.xpath(f"field[@name='{name}']")
            self.assertEqual(field.get("column_invisible"), "1", name)
        [rental_qty] = order_lines.xpath("field[@name='rental_qty']")
        self.assertFalse(rental_qty.get("column_invisible"))
        self.assertEqual(rental_qty.get("invisible"), "not rental")
        self.assertEqual(rental_qty.get("required"), "rental")

    def test_order_line_list_extends_and_sells_rentals(self):
        """The line form with these fields only shows on small screens, so the
        list has them too, as optional columns."""
        order_lines = self._order_line_list()
        for name in ("rental_type", "extension_rental_id", "sell_rental_id"):
            [field] = order_lines.xpath(f"field[@name='{name}']")
            self.assertNotEqual(field.get("column_invisible"), "1", name)
            self.assertTrue(field.get("optional"), name)


@tagged("post_install", "-at_install")
class TestRentalDataUpdate(RentalCommon):
    """Maintainer review, round 2, point 6."""

    def _load_rental_data(self, mode):
        convert_file(self.env, "sale_rental", "data/rental_data.xml", {}, mode=mode)

    def test_update_keeps_rentals_off(self):
        """Bug: every update of the module allowed rentals again on the main
        warehouse, overriding a user who had turned them off."""
        warehouse = self.env.ref("stock.warehouse0")
        warehouse.rental_allowed = False
        self._load_rental_data("update")
        self.assertFalse(warehouse.rental_allowed)

    def test_installation_allows_rentals(self):
        """At installation the main warehouse allows rentals."""
        warehouse = self.env.ref("stock.warehouse0")
        warehouse.rental_allowed = False
        self._load_rental_data("init")
        self.assertTrue(warehouse.rental_allowed)
