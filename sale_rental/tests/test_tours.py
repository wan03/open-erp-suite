# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Browser tours of a rental delivered and returned in several parts
(issue #260, point 4)."""

from odoo import Command
from odoo.tests import HttpCase, tagged


class RentalTourCommon(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.warehouse.rental_allowed = True
        cls.customer = cls.env["res.partner"].create(
            {"name": "Eventos Ficticios de Tour"}
        )
        cls.stage = cls.env["product.product"].create(
            {"name": "Tarima de tour", "type": "consu", "is_storable": True}
        )
        cls.stage_rental = cls.env["product.product"].create(
            {
                "name": "Alquiler de tarima de tour",
                "type": "service",
                "uom_id": cls.env.ref("uom.product_uom_day").id,
                "list_price": 40.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": cls.stage.id,
            }
        )
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": cls.stage.id,
                "inventory_quantity": 5,
                "location_id": cls.warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()
        order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "warehouse_id": cls.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.stage_rental.id,
                            "rental": True,
                            "rental_type": "new_rental",
                            "rental_qty": 3,
                            "start_date": "2026-04-06",
                            "end_date": "2026-04-08",
                            "product_uom_qty": 9,
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        cls.rental = cls.env["sale.rental"].search([("start_order_id", "=", order.id)])
        # Two of the three items delivered, one of them back.
        cls._validate(order, cls.warehouse.rental_out_location_id, 2)
        cls._validate(order, cls.warehouse.rental_in_location_id, 1)

    @classmethod
    def _validate(cls, order, destination, qty):
        picking = order.picking_ids.filtered(
            lambda p: p.state not in ("done", "cancel")
            and p.location_dest_id == destination
        )
        picking.action_assign()
        picking.move_ids.write({"quantity": qty, "picked": True})
        picking.with_context(skip_backorder=True).button_validate()

    def _run(self):
        self.assertEqual(self.rental.qty_with_customer, 1)
        self.start_tour(
            "/odoo/action-sale_rental.sale_rental_action",
            "sale_rental_split_form_tour",
            login="admin",
        )


@tagged("post_install", "-at_install")
class TestRentalSplitTour(RentalTourCommon):
    def test_split_rental_form(self):
        """#260-4: the form of a rental delivered and returned in parts shows
        its quantities and every transfer."""
        self._run()


@tagged("post_install", "-at_install")
class TestRentalSplitTourPhone(RentalTourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_split_rental_form_phone(self):
        """#260-4: the same form on a phone-sized screen."""
        self._run()
