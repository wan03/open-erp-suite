# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command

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
