# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Selling, extending and showing a rental delivered or returned in several
parts (issue #260).

The vendored code followed one delivery move, one return move and one sale
move per rental. With several, selling the rented items cancelled one return
move only (and failed when that move was already done), was refused while a
delivery backorder was open, an extension moved the date of one return move
only, and the rental's form showed the state of one move.
"""

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import RentalFlowCommon

END = fields.Date.to_date("2026-03-04")
EXTENDED_END = fields.Date.to_date("2026-03-07")


@tagged("post_install", "-at_install")
class TestRentalSplitSale(RentalFlowCommon):
    """#260 points 1 and 2: selling the items of a rental."""

    def test_sell_after_partial_return(self):
        """#260-1: after a partial return, the first return move is done.
        Selling cancels the open return moves instead of failing on it."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        self.assertEqual(len(self._open(self._return_moves(order))), 1)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self.assertFalse(self._open(self._return_moves(order)))
        self.assertEqual(rental.state, "sell_progress")
        # The item still with the customer is sold.
        self._process(self._open_picking(sale, False), 1, backorder=False)
        self.assertEqual(rental.state, "sold")

    def _two_open_returns(self):
        """A rental of three items delivered in two parts. The return of the
        first part is printed, so the second part gets a return of its own:
        two return moves are open."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._open_picking(order, self.rental_in).printed = True
        self._deliver(order, 1)
        open_returns = self._open(self._return_moves(order))
        self.assertEqual(len(open_returns), 2)
        self.assertEqual(len(open_returns.picking_id), 2)
        self.assertEqual(sum(open_returns.mapped("product_qty")), 3)
        return order, rental, open_returns

    def test_sell_after_split_delivery(self):
        """#260-1: a rental delivered in two parts has two open return
        moves: the sale cancels both, not only one."""
        order, rental, open_returns = self._two_open_returns()
        sale = self._sell_order(rental)
        sale.action_confirm()
        self.assertEqual(set(open_returns.mapped("state")), {"cancel"})
        self.assertFalse(self._open(self._return_moves(order)))
        self.assertEqual(rental.state, "sell_progress")

    def test_sell_while_delivery_backorder_is_open(self):
        """#260-2: some items are with the customer, the rest is still to be
        delivered: the sale is accepted. The items delivered afterwards are
        not expected back, since they are sold."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self.assertFalse(self._open(self._return_moves(order)))
        self.assertEqual(rental.state, "sell_progress")
        self._deliver(order, 1)
        self.assertFalse(self._open(self._return_moves(order)))
        self.assertEqual(rental.state, "sell_progress")
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")

    def test_cancelled_sale_lets_later_deliveries_come_back(self):
        """#260-2: once the sale is cancelled, an item delivered afterwards
        is expected back again. #279-2: so is the item the customer had when
        the sale was cancelled."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1)
        sale = self._sell_order(rental)
        sale.action_confirm()
        sale.action_cancel()
        self._deliver(order, 1)
        open_returns = self._open(self._return_moves(order))
        self.assertEqual(sum(open_returns.mapped("product_qty")), 2)

    def test_sell_refused_before_any_delivery(self):
        """#260-2: nothing is with the customer yet: the sale is refused, as
        before."""
        order, rental = self._confirmed_rental(rental_qty=2)
        sale = self._sell_order(rental)
        with self.assertRaisesRegex(UserError, "has not been delivered"):
            sale.action_confirm()

    def test_sell_refused_once_everything_is_back(self):
        """#260-1: every item is back: there is nothing left to sell from the
        customer's hands."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        self._return(order, 1)
        self.assertEqual(rental.state, "in")
        sale = self._sell_order(rental)
        with self.assertRaisesRegex(UserError, "none of its items is still out"):
            sale.action_confirm()

    def test_sell_rental_delivered_in_one_part(self):
        """#260: a rental delivered in one part behaves as before: its return
        move is cancelled and the items are sold."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        return_move = self._open(self._return_moves(order))
        self.assertEqual(len(return_move), 1)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self.assertEqual(return_move.state, "cancel")
        self.assertEqual(rental.state, "sell_progress")
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")


@tagged("post_install", "-at_install")
class TestRentalSplitExtension(RentalFlowCommon):
    """#260 point 3: extending a rental moves every open return."""

    def _open_return_dates(self, order):
        return {move.date.date() for move in self._open(self._return_moves(order))}

    def test_extension_after_partial_return(self):
        """#260-3: the open return move gets the new end date; the done one
        keeps the date it was done."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        done_return = self._return_moves(order).filtered(lambda m: m.state == "done")
        done_date = done_return.date
        self._extend(rental, EXTENDED_END)
        self.assertEqual(rental.end_date, EXTENDED_END)
        self.assertEqual(self._open_return_dates(order), {EXTENDED_END})
        self.assertEqual(done_return.date, done_date)

    def test_extension_after_split_delivery(self):
        """#260-3: every open return move gets the new end date, including
        the one of items delivered after the extension."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._return(order, 1)
        self._extend(rental, EXTENDED_END)
        self._deliver(order, 1)
        open_returns = self._open(self._return_moves(order))
        self.assertEqual(sum(open_returns.mapped("product_qty")), 2)
        self.assertEqual(self._open_return_dates(order), {EXTENDED_END})

    def test_extension_moves_every_open_return(self):
        """#260-3: two open return moves, one per delivered part: the
        extension moves both, and cancelling it brings both back to the
        previous end date."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._open_picking(order, self.rental_in).printed = True
        self._deliver(order, 1)
        self.assertEqual(len(self._open(self._return_moves(order)).picking_id), 2)
        self.assertEqual(self._open_return_dates(order), {END})
        extension = self._extend(rental, EXTENDED_END)
        self.assertEqual(self._open_return_dates(order), {EXTENDED_END})
        extension.action_cancel()
        self.assertEqual(rental.end_date, END)
        self.assertEqual(self._open_return_dates(order), {END})

    def test_extension_of_rental_delivered_in_one_part(self):
        """#260: a rental delivered in one part behaves as before."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        return_move = self._open(self._return_moves(order))
        self.assertEqual(len(return_move), 1)
        self.assertEqual(return_move.date.date(), END)
        extension = self._extend(rental, EXTENDED_END)
        self.assertEqual(return_move.date.date(), EXTENDED_END)
        extension.action_cancel()
        self.assertEqual(return_move.date.date(), END)


@tagged("post_install", "-at_install")
class TestRentalSplitDisplay(RentalFlowCommon):
    """#260 point 4: the rental shows all its moves, with quantities."""

    def _quantities(self, rental):
        return {
            name: rental[name]
            for name in (
                "qty_delivered",
                "qty_to_deliver",
                "qty_returned",
                "qty_sold",
                "qty_scrapped",
                "qty_with_customer",
            )
        }

    def test_quantities_over_split_moves(self):
        """#260-4: delivered, returned, scrapped and sold quantities count
        every move of the rental."""
        order, rental = self._confirmed_rental(rental_qty=4)
        self.assertEqual(
            self._quantities(rental),
            {
                "qty_delivered": 0,
                "qty_to_deliver": 4,
                "qty_returned": 0,
                "qty_sold": 0,
                "qty_scrapped": 0,
                "qty_with_customer": 0,
            },
        )
        delivery = self._deliver(order, 3)
        self._return(order, 1)
        self._scrap(delivery, 1)
        self.assertEqual(
            self._quantities(rental),
            {
                "qty_delivered": 3,
                "qty_to_deliver": 1,
                "qty_returned": 1,
                "qty_sold": 0,
                "qty_scrapped": 1,
                "qty_with_customer": 1,
            },
        )
        self.assertEqual(len(rental.out_picking_ids), 2)
        self.assertEqual(len(rental.in_picking_ids), 2)
        self.assertEqual(rental.out_move_ids.location_dest_id, self.rental_out)
        self.assertEqual(sum(rental.out_move_ids.mapped("product_qty")), 4)
        self.assertEqual(
            rental.in_move_ids,
            self._return_moves(order).filtered(lambda m: m.state != "cancel"),
        )
        self._deliver(order, 1)
        sale = self._sell_order(rental)
        sale.action_confirm()
        self._process(self._open_picking(sale, False), 2)
        self.assertEqual(rental.state, "sold")
        self.assertEqual(rental.sell_picking_ids, sale.picking_ids)
        self.assertEqual(
            self._quantities(rental),
            {
                "qty_delivered": 4,
                "qty_to_deliver": 0,
                "qty_returned": 1,
                "qty_sold": 2,
                "qty_scrapped": 1,
                "qty_with_customer": 0,
            },
        )

    def test_quantities_of_rental_delivered_in_one_part(self):
        """#260: one delivery and one return, as before."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self.assertEqual(rental.qty_with_customer, 2)
        self.assertEqual(rental.out_picking_ids, rental.out_picking_id)
        self.assertEqual(rental.in_picking_ids, rental.in_picking_id)
        self._return(order, 2)
        self.assertEqual(rental.qty_returned, 2)
        self.assertEqual(rental.qty_with_customer, 0)
        self.assertEqual(rental.state, "in")

    def test_display_name_follows_every_move(self):
        """#260-4: the name of the rental shows its state once the last
        part is back, not the state it had when it was first read."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self.assertTrue(rental.display_name.endswith("(Out)"))
        self._return(order, 1)
        self.assertTrue(rental.display_name.endswith("(Out)"))
        self._return(order, 1)
        self.assertTrue(rental.display_name.endswith("(Back In)"))

    def test_form_shows_quantities(self):
        """#260-4: the form shows the quantities instead of one move's
        state."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        form = Form(rental)
        self.assertEqual(form.qty_delivered, 2)
        self.assertEqual(form.qty_returned, 1)
        self.assertEqual(form.qty_with_customer, 1)
        self.assertEqual(len(form.in_picking_ids), 2)
        arch = self.env["sale.rental"].get_view(view_type="form")["arch"]
        for name in ("out_state", "in_state", "sell_state"):
            self.assertNotIn(f'name="{name}"', arch)
        arch = self.env["sale.rental"].get_view(view_type="list")["arch"]
        for name in ("out_state", "in_state"):
            self.assertNotIn(f'name="{name}"', arch)
        self.assertIn('name="qty_with_customer"', arch)

    def _salesman(self):
        """A salesperson who sees their own orders only, not the order of
        the rental."""
        salesman = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Vendedora Ficticia de Alquiler",
                    "login": "vendedora.partes@example.com",
                    "company_id": self.company.id,
                    "company_ids": [Command.set(self.company.ids)],
                    "group_ids": [
                        Command.set([self.env.ref("sales_team.group_sale_salesman").id])
                    ],
                }
            )
        )
        if "mrp.bom" in self.env:
            # Confirming an order looks for kits. sale_mrp lets salespeople read
            # them; it installs itself with mrp, except where automatic
            # installation is off, as in CI.
            salesman.group_ids += self.env.ref("mrp.group_mrp_user")
        return salesman

    def test_salesman_extends_and_sells_split_rental(self):
        """#260-1, #260-3: a salesperson extends, then sells, a rental
        delivered in two parts whose order is not theirs."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._open_picking(order, self.rental_in).printed = True
        self._deliver(order, 1)
        salesman = self._salesman()
        rental.invalidate_recordset()
        as_salesman = rental.with_user(salesman)
        extension = self._extend(as_salesman, EXTENDED_END)
        self.assertEqual(extension.user_id, salesman)
        self.assertEqual(
            {m.date.date() for m in self._open(self._return_moves(order))},
            {EXTENDED_END},
        )
        sale = self._sell_order(as_salesman)
        self.assertEqual(sale.user_id, salesman)
        sale.action_confirm()
        self.assertFalse(self._open(self._return_moves(order)))
        self.assertEqual(rental.state, "sell_progress")

    def test_salesman_reads_quantities(self):
        """#260-4: a salesperson sees the quantities and transfers of a
        rental whose order is not theirs, as in the list of rentals."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        salesman = self._salesman()
        rental.invalidate_recordset()
        as_salesman = rental.with_user(salesman)
        self.assertEqual(as_salesman.qty_with_customer, 1)
        self.assertEqual(len(as_salesman.in_picking_ids), 2)
        self.assertTrue(as_salesman.display_name.endswith("(Out)"))
