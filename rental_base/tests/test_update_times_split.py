# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
""" "Update Times" on a rental delivered or returned in several parts (issue
#279, point 3).

The wizard moved the date of one delivery move and one return move only: the
first of each, which may be done while others are still open. It then
refused the new end date of a rental whose first return was done, and left
the other open moves at the old dates.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.sale_rental.tests.common import RentalFlowCommon

START = fields.Date.to_date("2026-03-02")
END = fields.Date.to_date("2026-03-04")
NEW_START = fields.Date.to_date("2026-03-03")
NEW_END = fields.Date.to_date("2026-03-09")


@tagged("post_install", "-at_install")
class TestUpdateTimesSplit(RentalFlowCommon):
    def _update_times(self, order, start, end):
        wizard = (
            self.env["update.sale.line.date"]
            .with_context(active_id=order.id, active_model="sale.order")
            .create({"date_start": start, "date_end": end})
        )
        wizard.action_confirm()
        return wizard

    def _delivery_moves(self, order):
        return order.order_line.move_ids.filtered(
            lambda m: m.location_dest_id == self.rental_out
        )

    def _dates(self, moves):
        return {move.date.date() for move in moves}

    def test_new_end_after_partial_return(self):
        """#279-3: the open return gets the new end date; the done one keeps
        the date it was done, and the new end date is not refused."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        done_return = self._return_moves(order).filtered(lambda m: m.state == "done")
        done_date = done_return.date
        self._update_times(order, START, NEW_END)
        self.assertEqual(order.order_line.end_date, NEW_END)
        self.assertEqual(rental.end_date, NEW_END)
        self.assertEqual(self._dates(self._open(self._return_moves(order))), {NEW_END})
        self.assertEqual(done_return.date, done_date)

    def test_new_end_moves_every_open_return(self):
        """#279-3: a rental delivered in two parts has two open returns: both
        get the new end date."""
        order, rental = self._confirmed_rental(rental_qty=3)
        self._deliver(order, 2)
        self._open_picking(order, self.rental_in).printed = True
        self._deliver(order, 1)
        open_returns = self._open(self._return_moves(order))
        self.assertEqual(len(open_returns.picking_id), 2)
        self.assertEqual(self._dates(open_returns), {END})
        self._update_times(order, START, NEW_END)
        self.assertEqual(self._dates(open_returns), {NEW_END})

    def test_new_start_moves_the_rest_to_deliver(self):
        """#279-3: one item delivered, one still to deliver: a new start date
        moves the open delivery and leaves the done one as it is."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1)
        done_delivery = self._delivery_moves(order).filtered(
            lambda m: m.state == "done"
        )
        done_date = done_delivery.date
        self._update_times(order, NEW_START, NEW_END)
        self.assertEqual(order.order_line.start_date, NEW_START)
        self.assertEqual(
            self._dates(self._open(self._delivery_moves(order))), {NEW_START}
        )
        self.assertEqual(done_delivery.date, done_date)
        self.assertEqual(self._dates(self._open(self._return_moves(order))), {NEW_END})
        # The item delivered later is due at the new end date too.
        self._deliver(order, 1)
        self.assertEqual(self._dates(self._open(self._return_moves(order))), {NEW_END})

    def test_new_start_refused_once_everything_left(self):
        """#279-3: every item has left: the start date can no longer change,
        as before, and nothing moves."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 1)
        self._deliver(order, 1)
        with self.assertRaisesRegex(UserError, "start date"):
            self._update_times(order, NEW_START, NEW_END)
        self.assertEqual(self._dates(self._open(self._return_moves(order))), {END})

    def test_new_end_refused_once_everything_is_back(self):
        """#279-3: every item is back: the end date can no longer change, as
        before."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        self._return(order, 1)
        self._return(order, 1)
        with self.assertRaisesRegex(UserError, "end date"):
            self._update_times(order, START, NEW_END)

    def test_rental_in_one_part(self):
        """#279: one delivery and one return, as before: the return moves to
        the new end date."""
        order, rental = self._confirmed_rental(rental_qty=2)
        self._deliver(order, 2)
        return_move = self._open(self._return_moves(order))
        self.assertEqual(len(return_move), 1)
        self._update_times(order, START, NEW_END)
        self.assertEqual(return_move.date.date(), NEW_END)
