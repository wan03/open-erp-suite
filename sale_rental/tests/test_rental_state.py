# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""State of a rental after partial deliveries, returns, sales and scraps
(issue #230).

The vendored code read the state from a single stock move. A rental whose
items were delivered or returned in several parts got a state that did not
match where the items were: "Back In" after the first partial return,
"Ordered" after a partial delivery, and "Sell in progress" for good once a
first sale of the rented items was cancelled. The return reminder relies on
that state.
"""

from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.tests import tagged

from .common import RentalCommon


@tagged("post_install", "-at_install")
class TestRentalState(RentalCommon):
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

    def _sell_order(self, rental):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent.id,
                            "product_uom_qty": rental.rental_qty,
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

    # Returns

    def test_partial_return_keeps_rental_out(self):
        """#230: after a partial return, items are still with the customer:
        the rental is not "Back In" until the last one comes back."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self.assertEqual(rental.state, "out")
        self._return(order, 1)
        self.assertEqual(rental.state, "out")
        self._return(order, 1)
        self.assertEqual(rental.state, "in")

    def test_return_closed_short_keeps_rental_out(self):
        """#230: a return validated short without a backorder does not bring
        the missing item back; it is still out."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1, backorder=False)
        self.assertEqual(rental.state, "out")

    # Deliveries

    def test_partial_delivery_is_out(self):
        """#230: once part of the rental is delivered, the rental is out, even
        while the rest is still to be delivered."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self.assertEqual(rental.state, "ordered")
        self._deliver(order, 1)
        self.assertEqual(rental.state, "out")
        # The first item comes back, the second is still to be delivered.
        self._return(order, 1)
        self.assertEqual(rental.state, "out")
        self._deliver(order, 1)
        self.assertEqual(rental.state, "out")
        self._return(order, 1)
        self.assertEqual(rental.state, "in")

    def test_short_delivery_back_in_when_delivered_items_return(self):
        """#230: what was not delivered is not awaited back."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1, backorder=False)
        self.assertEqual(rental.state, "out")
        self._return(order, 1)
        self.assertEqual(rental.state, "in")

    # Sales of rented items

    def test_sold_after_a_cancelled_sale(self):
        """#230: the state follows every sale of the rented items, not only
        the first one, which may have been cancelled."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        first_sale = self._sell_order(rental)
        first_sale.action_confirm()
        self.assertEqual(rental.state, "sell_progress")
        first_sale.action_cancel()
        self.assertEqual(rental.state, "out")
        second_sale = self._sell_order(rental)
        second_sale.action_confirm()
        self.assertEqual(rental.state, "sell_progress")
        self._process(self._open_picking(second_sale, False), 2)
        self.assertEqual(rental.state, "sold")

    def test_partial_sale_delivery(self):
        """#230: the rental is sold once every rented item is delivered to
        the buyer; an item whose sale delivery is cancelled stays out."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self._process(self._open_picking(sale, False), 1)
        self.assertEqual(rental.state, "sell_progress")
        self._open_picking(sale, False).action_cancel()
        self.assertEqual(rental.state, "out")

    # Scraps

    def test_scrapped_items_are_accounted_for(self):
        """#230: an item scrapped from the rental's return or delivery
        counts as no longer with the customer."""
        order, rental = self._confirmed_rental(rental_qty=3)
        delivery = self._deliver(order, 3)
        self._return(order, 1)
        self.assertEqual(rental.state, "out")
        self._scrap(self._open_picking(order, self.rental_in), 1)
        self.assertEqual(rental.state, "out")
        self._scrap(delivery, 1)
        self.assertEqual(rental.state, "in")

    def test_scrap_from_a_shared_picking_is_not_counted(self):
        """#230: a scrap from a picking shared by two rentals of the same
        product cannot be told apart; it brings neither rental back in."""
        order = self._rental_order(rental_qty=1)
        order.order_line = [
            Command.create(
                {
                    "product_id": self.tent_rental.id,
                    "rental": True,
                    "rental_type": "new_rental",
                    "rental_qty": 1,
                    "start_date": "2026-03-02",
                    "end_date": "2026-03-04",
                    "product_uom_qty": 3,
                }
            )
        ]
        order.action_confirm()
        rentals = self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        self.assertEqual(len(rentals), 2)
        delivery = self._open_picking(order, self.rental_out)
        self.assertEqual(len(delivery.move_ids), 2)
        delivery.action_assign()
        delivery.move_ids.picked = True
        delivery.button_validate()
        self.assertEqual(delivery.state, "done")
        self.assertEqual(set(rentals.mapped("state")), {"out"})
        self._scrap(delivery, 1)
        self.assertEqual(set(rentals.mapped("state")), {"out"})

    # Return reminder

    def _reminded_rentals(self, rental):
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("sale_rental.send_return_reminder", "True")
        params.set_param("sale_rental.reminder_days", "2")
        template = self.env.ref("sale_rental.mail_template_rental_return_reminder")
        today = rental.end_date - relativedelta(days=2)
        with (
            patch.object(fields.Date, "today", return_value=today),
            patch.object(type(template), "send_mail") as send_mail,
        ):
            self.env["sale.rental"].cron_send_return_reminders()
        return {call.args[0] for call in send_mail.call_args_list}

    def test_reminder_after_partial_return(self):
        """#230: the customer is still reminded of the items not returned."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        self.assertIn(rental.id, self._reminded_rentals(rental))
        self._return(order, 1)
        self.assertNotIn(rental.id, self._reminded_rentals(rental))

    def test_reminder_after_partial_delivery(self):
        """#230: a partly delivered rental is reminded too."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self.assertNotIn(rental.id, self._reminded_rentals(rental))
        self._deliver(order, 1)
        self.assertIn(rental.id, self._reminded_rentals(rental))
