# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Selling what is left of a rental, and cancelling that sale (issue #279,
points 1 and 2).

After a partial return, the sale line had to be for the whole rental
quantity, so its delivery waited for items that were back in stock. Once
such a sale was cancelled, nothing was expected back any more, although the
customer still had the items.
"""

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import RentalFlowCommon

END = fields.Date.to_date("2026-03-04")
EXTENDED_END = fields.Date.to_date("2026-03-07")


@tagged("post_install", "-at_install")
class TestRentalSellWhatIsLeft(RentalFlowCommon):
    """#279 point 1: a sale of rented items is for the items still with the
    customer plus those still to be delivered, and no more."""

    def test_line_proposes_what_is_left(self):
        """#279-1: choosing the rental on a sale line proposes the items
        still with the customer, not the rental quantity."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 3)
        self._return(order, 1)
        sale_form = Form(self.env["sale.order"])
        sale_form.partner_id = self.customer
        with sale_form.order_line.new() as line:
            line.product_id = self.tent
            line.sell_rental_id = rental
            self.assertEqual(line.product_uom_qty, 2)
        sale = sale_form.save()
        self.assertEqual(sale.order_line.product_uom_qty, 2)

    def test_sale_delivery_does_not_wait_for_returned_items(self):
        """#279-1: after a partial return, the sale delivers the two items
        still with the customer at once and the rental is sold."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 3)
        self._return(order, 1)
        sale = self._sell_order(rental)
        self.assertEqual(sale.order_line.product_uom_qty, 2)
        sale.action_confirm()
        self.assertFalse(self._open(self._return_moves(order)))
        picking = self._open_picking(sale, False)
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self.assertEqual(sum(picking.move_ids.mapped("product_uom_qty")), 2)
        self.assertEqual(sum(picking.move_ids.mapped("quantity")), 2)
        self._process(picking, 2, backorder=False)
        self.assertEqual(rental.state, "sold")
        self.assertEqual(rental.qty_sold, 2)
        self.assertEqual(rental.qty_returned, 1)
        self.assertEqual(rental.qty_with_customer, 0)

    def test_sell_more_than_what_is_left_is_refused(self):
        """#279-1: the whole rental quantity is no longer accepted once some
        items are back."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 3)
        self._return(order, 1)
        with self.assertRaisesRegex(ValidationError, "still with the customer"):
            self._sell_order(rental, qty=3)

    def test_sell_less_than_what_is_left_is_refused(self):
        """#279-1: every open return of the rental is cancelled by the sale,
        so the sale is for every item left (default of the question asked on
        the issue)."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 3)
        with self.assertRaisesRegex(ValidationError, "still with the customer"):
            self._sell_order(rental, qty=2)

    def test_items_still_to_deliver_are_sold_too(self):
        """#279-1: two items delivered, one of them back, one still to
        deliver: the sale is for two items. The one delivered afterwards is
        not expected back and goes to the buyer."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._return(order, 1)
        self.assertEqual(rental.qty_with_customer, 1)
        self.assertEqual(rental.qty_to_deliver, 1)
        sale = self._sell_order(rental)
        self.assertEqual(sale.order_line.product_uom_qty, 2)
        sale.action_confirm()
        self._deliver(order, 1)
        self.assertFalse(self._open(self._return_moves(order)))
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")

    def test_quantity_checked_again_at_confirmation(self):
        """#279-1: an item comes back between the quotation and its
        confirmation: the confirmation is refused, and says how many items
        are left."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        sale = self._sell_order(rental)
        self._return(order, 1)
        # The refused confirmation is rolled back, as it is in the web client.
        with (
            self.assertRaisesRegex(UserError, "still with the customer"),
            self.env.cr.savepoint(),
        ):
            sale.action_confirm()
        self.env.clear()
        self.assertEqual(sale.state, "draft")
        sale.order_line.product_uom_qty = 1
        sale.action_confirm()
        self.assertEqual(rental.state, "sell_progress")

    def test_quantity_in_another_unit(self):
        """#279-1: the quantity of the line is compared in the unit of the
        rented product."""
        self._set_rental_stock(self.warehouse, self.tent, 12)
        order, rental = self._confirmed_rental(rental_qty=12)
        self._deliver(order, 12)
        sale = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent.id,
                            "product_uom_qty": 1,
                            "product_uom_id": self.env.ref("uom.product_uom_dozen").id,
                            "sell_rental_id": rental.id,
                        }
                    )
                ],
            }
        )
        sale.action_confirm()
        self.assertEqual(rental.state, "sell_progress")

    def test_rental_in_one_part_sells_its_whole_quantity(self):
        """#279: a rental delivered in one part and never returned is sold
        for its whole quantity, as before."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        sale = self._sell_order(rental, qty=2)
        sale.action_confirm()
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")


@tagged("post_install", "-at_install")
class TestRentalCancelSale(RentalFlowCommon):
    """#279 point 2: cancelling a sale of rented items expects back the items
    still with the customer."""

    def _open_returns(self, order):
        return self._open(self._return_moves(order))

    def _sold_and_cancelled(self, order, rental):
        sale = self._sell_order(rental)
        sale.action_confirm()
        self.assertFalse(self._open_returns(order))
        sale.action_cancel()
        return sale

    def test_cancel_after_partial_return(self):
        """#279-2: two items are with the customer after a partial return:
        cancelling the sale creates a return of two, due at the end date, and
        the rental is out again until they are back."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 3)
        self._return(order, 1)
        self._sold_and_cancelled(order, rental)
        returns = self._open_returns(order)
        self.assertEqual(sum(returns.mapped("product_qty")), 2)
        self.assertEqual({move.date.date() for move in returns}, {END})
        self.assertEqual(returns.picking_id.picking_type_id, self.warehouse.in_type_id)
        self.assertEqual(returns.location_dest_id, self.rental_in)
        self.assertLessEqual(returns, rental.in_move_ids)
        self.assertEqual(rental.state, "out")
        self.assertEqual(rental.qty_with_customer, 2)
        self._return(order, 2)
        self.assertEqual(rental.state, "in")

    def test_cancel_counts_neither_returned_scrapped_nor_sold(self):
        """#279-2: of four items delivered, one came back, one was scrapped
        and one was delivered to the buyer before the sale was cancelled:
        one item is expected back."""
        order, rental = self._confirmed_rental(rental_qty=4)
        delivery = self._deliver(order, 4)
        self._return(order, 1)
        self._scrap(delivery, 1)
        sale = self._sell_order(rental)
        self.assertEqual(sale.order_line.product_uom_qty, 2)
        sale.action_confirm()
        self._process(self._open_picking(sale, False), 1)
        sale.action_cancel()
        returns = self._open_returns(order)
        self.assertEqual(sum(returns.mapped("product_qty")), 1)
        self.assertEqual(rental.qty_sold, 1)
        self.assertEqual(rental.qty_with_customer, 1)
        self.assertEqual(rental.state, "out")

    def test_cancel_due_at_extended_end(self):
        """#279-2: the return is due at the end date of the rental with its
        extensions."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._extend(rental, EXTENDED_END)
        self._sold_and_cancelled(order, rental)
        returns = self._open_returns(order)
        self.assertEqual(sum(returns.mapped("product_qty")), 2)
        self.assertEqual({move.date.date() for move in returns}, {EXTENDED_END})

    def test_cancel_then_deliver_the_rest(self):
        """#279-2: an item was with the customer when the sale was cancelled,
        another one is delivered afterwards: both are expected back."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1)
        self._sold_and_cancelled(order, rental)
        self.assertEqual(sum(self._open_returns(order).mapped("product_qty")), 1)
        self._deliver(order, 1)
        self.assertEqual(sum(self._open_returns(order).mapped("product_qty")), 2)
        self.assertEqual(rental.state, "out")

    def test_cancel_after_everything_was_sold(self):
        """#279-2: every item sold was delivered to the buyer: there is
        nothing to bring back after the cancellation."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")
        sale._action_cancel()
        self.assertFalse(self._open_returns(order))
        self.assertEqual(rental.state, "sold")

    def test_cancel_quotation_creates_nothing(self):
        """#279-2: a quotation never cancelled the returns: cancelling it
        adds none."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        returns = self._open_returns(order)
        sale = self._sell_order(rental)
        sale.action_cancel()
        self.assertEqual(self._open_returns(order), returns)

    def test_cancel_sale_of_rental_in_one_part(self):
        """#279: a rental delivered in one part is expected back whole after
        the sale is cancelled, at its end date, as before the sale."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._sold_and_cancelled(order, rental)
        returns = self._open_returns(order)
        self.assertEqual(len(returns), 1)
        self.assertEqual(returns.product_qty, 2)
        self.assertEqual(returns.date.date(), END)
        self.assertEqual(rental.state, "out")
        self._return(order, 2)
        self.assertEqual(rental.state, "in")

    def test_salesman_cancels_sale_of_rental_not_theirs(self):
        """#279-2: a salesperson who sees their own orders only cancels their
        sale of a rental whose order is another salesperson's."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        salesman = self._salesman()
        rental.invalidate_recordset()
        as_salesman = rental.with_user(salesman)
        sale = self._sell_order(as_salesman)
        self.assertEqual(sale.order_line.product_uom_qty, 1)
        sale.action_confirm()
        sale.action_cancel()
        self.assertEqual(sum(self._open_returns(order).mapped("product_qty")), 1)

    def _salesman(self):
        salesman = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Vendedor Ficticio de Ventas",
                    "login": "vendedor.ventas@example.com",
                    "company_id": self.company.id,
                    "company_ids": [(6, 0, self.company.ids)],
                    "group_ids": [
                        (6, 0, [self.env.ref("sales_team.group_sale_salesman").id])
                    ],
                }
            )
        )
        if "mrp.bom" in self.env:
            # Confirming an order looks for kits; sale_mrp lets salespeople
            # read them, but CI installs modules without the bridges.
            salesman.group_ids += self.env.ref("mrp.group_mrp_user")
        return salesman
