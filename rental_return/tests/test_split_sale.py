# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #279, point 4: the pending, lost and returned quantities of this
module agree with sale_rental's state after selling what is left of a
rental, cancelling that sale, and "Update Times" on a rental returned in
parts."""

from odoo import Command
from odoo.tests import freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestSplitSale(RentalReturnCommon):
    def _return_good(self, order, qty, moment):
        wizard = self._return_wizard(order, moment)
        wizard.line_ids.qty_good = qty
        self._confirm_wizard(wizard, moment)

    def _sell(self, rental, qty, moment):
        with freeze_time(local(moment)):
            sale = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.gen.id,
                                "product_uom_qty": qty,
                                "price_unit": 55000.0,
                                "sell_rental_id": rental.id,
                            }
                        )
                    ],
                }
            )
            sale.action_confirm()
        return sale

    def _deliver_sale(self, sale, moment):
        with freeze_time(local(moment)):
            picking = sale.picking_ids
            picking.action_assign()
            for move in picking.move_ids:
                move.write({"quantity": move.product_uom_qty, "picked": True})
            picking.button_validate()
        return picking

    def test_sell_what_is_left(self):
        """#279-4 (point 1): 1 GEN of RA is back, the other is sold: 1
        returned, 1 sold, nothing pending or overdue, while sale_rental shows
        the sale in progress; once delivered to the buyer, the rental is
        sold."""
        order, rental = self._rental_ra()
        self._return_good(order, 1, "2027-03-02 10:00")
        sale = self._sell(rental, 1, "2027-03-02 12:00")
        self.assertEqual(rental.state, "sell_progress")
        self.assertEqual(rental.qty_returned, 1)
        self.assertEqual(rental.qty_sold, 1)
        self.assertEqual(rental.qty_lost, 0)
        self.assertEqual(rental.qty_pending, 0)
        self.assertEqual(rental.return_status, "returned")
        self.assertFalse(rental._rental_open_return_moves())
        with freeze_time(local("2027-03-05 10:00")):
            rental.invalidate_recordset(["is_overdue"])
            self.assertFalse(rental.is_overdue)
        picking = self._deliver_sale(sale, "2027-03-02 15:00")
        self.assertEqual(picking.state, "done")
        self.assertEqual(rental.state, "sold")
        self.assertEqual(rental.qty_sold, 1)
        self.assertEqual(rental.qty_pending, 0)

    def test_cancel_sale(self):
        """#279-4 (point 2): the sale of the GEN left is cancelled: it is
        pending again, sold 0, due at the end date, and sale_rental shows the
        rental out; returning it with the wizard closes the rental."""
        order, rental = self._rental_ra()
        self._return_good(order, 1, "2027-03-02 10:00")
        sale = self._sell(rental, 1, "2027-03-02 12:00")
        with freeze_time(local("2027-03-02 13:00")):
            sale.action_cancel()
        self.assertEqual(rental.state, "out")
        self.assertEqual(rental.qty_sold, 0)
        self.assertEqual(rental.qty_returned, 1)
        self.assertEqual(rental.qty_lost, 0)
        self.assertEqual(rental.qty_pending, 1)
        self.assertEqual(rental.qty_with_customer, 1)
        self.assertEqual(rental.return_status, "partial")
        moves = rental._rental_open_return_moves()
        self.assertEqual(sum(moves.mapped("product_uom_qty")), 1)
        self.assertEqual({m.date.date() for m in moves}, {rental.end_date})
        self.assertEqual(rental.due_at, local("2027-03-03 18:00"))
        self._return_good(order, 1, "2027-03-03 17:00")
        self.assertEqual(rental.qty_pending, 0)
        self.assertEqual(rental.return_status, "returned")
        self.assertEqual(rental.state, "in")

    def test_cancel_sale_after_loss(self):
        """#279-4 (point 2): of 3 GEN, 1 is back and 1 declared lost; the
        sale of the last one is cancelled: 1 pending again, the lost one is
        not expected back."""
        order = self._rental_order(rental_qty=3)
        self._deliver(order, "2027-03-01 09:00")
        rental = self._rental(order)
        self._return_good(order, 1, "2027-03-02 10:00")
        wizard = self._return_wizard(order, "2027-03-02 11:00", user=self.user_sal)
        wizard.line_ids.qty_lost = 1
        self._confirm_wizard(wizard, "2027-03-02 11:00")
        self.assertEqual(rental.qty_lost, 1)
        self.assertEqual(rental.qty_pending, 1)
        sale = self._sell(rental, 1, "2027-03-02 12:00")
        self.assertEqual(rental.qty_pending, 0)
        with freeze_time(local("2027-03-02 13:00")):
            sale.action_cancel()
        self.assertEqual(rental.qty_pending, 1)
        self.assertEqual(rental.qty_lost, 1)
        self.assertEqual(rental.qty_returned, 1)
        self.assertEqual(rental.qty_with_customer, 1)
        self.assertEqual(rental.state, "out")
        self.assertEqual(
            sum(rental._rental_open_return_moves().mapped("product_uom_qty")), 1
        )

    def test_update_times_after_partial_return(self):
        """#279-4 (point 3): "Update Times" after 1 GEN of RA is back moves
        the return of the other one: the due moment follows, the quantities
        do not change."""
        order, rental = self._rental_ra()
        self._return_good(order, 1, "2027-03-02 10:00")
        wizard = (
            self.env["update.sale.line.date"]
            .with_context(active_id=order.id, active_model="sale.order")
            .create({"date_start": "2027-03-01", "date_end": "2027-03-05"})
        )
        wizard.action_confirm()
        self.assertEqual(str(rental.end_date), "2027-03-05")
        self.assertEqual(rental.due_at, local("2027-03-05 18:00"))
        moves = rental._rental_open_return_moves()
        self.assertEqual(sum(moves.mapped("product_uom_qty")), 1)
        self.assertEqual({str(m.date.date()) for m in moves}, {"2027-03-05"})
        self.assertEqual(rental.qty_returned, 1)
        self.assertEqual(rental.qty_pending, 1)
        self.assertEqual(rental.return_status, "partial")
        self.assertEqual(rental.state, "out")
