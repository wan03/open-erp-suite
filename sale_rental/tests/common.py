# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from dateutil.relativedelta import relativedelta

from odoo import Command, fields

from odoo.addons.base.tests.common import BaseCommon


def order_lines_as_cards_view(env):
    """An order form whose lines are shown as cards, as the web client shows
    them on small screens: a line is then entered in the order's line form
    (``Form`` uses the list when it is editable)."""
    return env["ir.ui.view"].create(
        {
            "name": "sale_rental.test.order_lines_as_cards",
            "model": "sale.order",
            "inherit_id": env.ref("sale.view_order_form").id,
            "mode": "primary",
            "arch": """
                <field name="order_line" position="attributes">
                    <attribute name="mode">kanban</attribute>
                </field>
            """,
        }
    )


class RentalCommon(BaseCommon):
    """Fictional data for the tests added by the 19.0 port.

    The tests do not rely on demo data, on the main company's warehouse or on
    which other modules are installed: each test class creates its own company,
    warehouse, customer and products.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({"name": "Alquileres Ficticios"})
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                allowed_company_ids=[cls.company.id],
                tracking_disable=True,
            )
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.warehouse.rental_allowed = True
        cls.customer = cls.env["res.partner"].create(
            {"name": "Cliente Ficticio de Alquiler", "company_id": cls.company.id}
        )
        cls.uom_day = cls.env.ref("uom.product_uom_day")
        cls.tent = cls.env["product.product"].create(
            {
                "name": "Carpa de prueba",
                "type": "consu",
                "is_storable": True,
                "company_id": cls.company.id,
            }
        )
        cls.tent_rental = cls.env["product.product"].create(
            {
                "name": "Alquiler de carpa de prueba",
                "type": "service",
                "uom_id": cls.uom_day.id,
                "list_price": 25.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": cls.tent.id,
                "company_id": cls.company.id,
            }
        )

    @classmethod
    def _set_rental_stock(cls, warehouse, product, qty):
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": product.id,
                "inventory_quantity": qty,
                "location_id": warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()

    def _rental_order(self, warehouse=None, rental_qty=1, days=3, **order_vals):
        warehouse = warehouse or self.warehouse
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": warehouse.company_id.id,
                "warehouse_id": warehouse.id,
                **order_vals,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent_rental.id,
                            "rental": True,
                            "rental_type": "new_rental",
                            "rental_qty": rental_qty,
                            "start_date": "2026-03-02",
                            "end_date": f"2026-03-{1 + days:02d}",
                            "product_uom_qty": rental_qty * days,
                        }
                    )
                ],
            }
        )

    def _rental_moves(self, order):
        return order.order_line.move_ids.filtered(lambda m: m.state != "cancel")


class RentalFlowCommon(RentalCommon):
    """Helpers to deliver, return, sell and scrap the items of a rental in
    several parts (issues #230 and #260)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_rental_stock(cls.warehouse, cls.tent, 10)
        cls.rental_in = cls.warehouse.rental_in_location_id
        cls.rental_out = cls.warehouse.rental_out_location_id

    def _confirmed_rental(self, rental_qty=2):
        order = self._rental_order(rental_qty=rental_qty)
        order.action_confirm()
        rental = self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        self.assertEqual(len(rental), 1)
        return order, rental

    def _open_picking(self, order, destination):
        picking = order.picking_ids.filtered(
            lambda p: p.state not in ("done", "cancel")
            and (
                p.location_dest_id == destination
                if destination
                else p.location_dest_id.usage == "customer"
            )
        )
        self.assertEqual(len(picking), 1)
        return picking

    def _process(self, picking, qty, backorder=True):
        """Validate ``qty`` units of the single product of ``picking``. The
        rest goes to a backorder, or is cancelled if ``backorder`` is False."""
        picking.action_assign()
        move = picking.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
        self.assertEqual(len(move), 1)
        move.quantity = qty
        move.picked = True
        context = {"skip_backorder": True}
        if not backorder:
            context["picking_ids_not_to_backorder"] = picking.ids
        picking.with_context(**context).button_validate()
        return picking

    def _deliver(self, order, qty, backorder=True):
        return self._process(self._open_picking(order, self.rental_out), qty, backorder)

    def _return(self, order, qty, backorder=True):
        return self._process(self._open_picking(order, self.rental_in), qty, backorder)

    def _sell_order(self, rental, qty=None):
        """A quotation that sells the items of ``rental``: by default, those
        still with the customer and those still to be delivered (#279-1)."""
        if qty is None:
            qty = rental.qty_with_customer + rental.qty_to_deliver
        return rental.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent.id,
                            "product_uom_qty": qty,
                            "sell_rental_id": rental.id,
                        }
                    )
                ],
            }
        )

    def _scrap(self, picking, qty):
        scrap = self.env["stock.scrap"].create(
            {
                "product_id": self.tent.id,
                "scrap_qty": qty,
                "picking_id": picking.id,
                "company_id": self.company.id,
            }
        )
        self.assertEqual(scrap.location_id, self.rental_out)
        scrap.do_scrap()
        return scrap

    def _extend(self, rental, end_date):
        """Confirm an order that extends ``rental`` up to ``end_date``."""
        start = rental.end_date + relativedelta(days=1)
        end = fields.Date.to_date(end_date)
        days = (end - start).days + 1
        order = rental.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent_rental.id,
                            "rental": True,
                            "rental_type": "rental_extension",
                            "extension_rental_id": rental.id,
                            "rental_qty": rental.rental_qty,
                            "start_date": start,
                            "end_date": end,
                            "product_uom_qty": rental.rental_qty * days,
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        return order

    def _return_moves(self, order):
        return order.order_line.move_ids.filtered(
            lambda m: m.location_id == self.rental_out
            and m.location_dest_id == self.rental_in
        )

    def _open(self, moves):
        return moves.filtered(lambda m: m.state not in ("done", "cancel"))
