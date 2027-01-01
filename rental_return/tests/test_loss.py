# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestLoss(RentalReturnCommon):
    def _return_one_then_lose_one(self, order):
        wizard = self._return_wizard(order, "2027-03-03 17:00")
        wizard.line_ids.qty_good = 1
        self._confirm_wizard(wizard, "2027-03-03 17:00")
        wizard = self._return_wizard(order, "2027-03-05 10:00", user=self.user_sal)
        line = wizard.line_ids
        line.qty_lost = 1
        # R14, R21: the loss amount defaults to the replacement value
        self.assertEqual(line.loss_amount, 60000.0)
        return wizard

    def test_t16_loss_compensation(self):
        """T16 (R20, R73, R31): 1 GEN returned on time, the other declared
        lost at 03-05 10:00 under L4 compensation: the open return move is
        cancelled, a done scrap from Rental Out exists, RA is "Closed with a
        loss" with 1 lost and 0 pending, and a loss charge of 60,000.00 on
        the loss product without tax. The late-fee extension point gets the
        declaration and its moment."""
        order, rental = self._rental_ra()
        wizard = self._return_one_then_lose_one(order)
        open_move = rental._rental_open_return_moves()
        self.assertEqual(open_move.product_uom_qty, 1)
        losses = []
        Rental = type(self.env["sale.rental"])
        original = Rental._rental_return_on_loss

        def record(rental_self, loss):
            losses.append(loss)
            return original(rental_self, loss)

        with patch.object(Rental, "_rental_return_on_loss", record):
            self._confirm_wizard(wizard, "2027-03-05 10:00")
        self.assertEqual(open_move.state, "cancel")
        loss = rental.loss_ids
        self.assertEqual(losses, [loss])
        self.assertEqual(loss.quantity, 1)
        self.assertEqual(loss.moment, local("2027-03-05 10:00"))
        self.assertEqual(loss.treatment, "compensation")
        self.assertEqual(loss.scrap_id.state, "done")
        self.assertEqual(
            loss.scrap_id.location_id, self.warehouse.rental_out_location_id
        )
        self.assertEqual(loss.scrap_id.origin, order.name)
        self.assertEqual(loss.scrap_id.scrap_qty, 1)
        self.assertEqual(rental.qty_lost, 1)
        self.assertEqual(rental.qty_pending, 0)
        self.assertEqual(rental.return_status, "closed_loss")
        charge = rental.charge_ids
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.kind, "loss")
        self.assertEqual(charge.amount, 60000.0)
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.loss_id, loss)
        self.assertEqual(charge.product_id, self.company.rental_charge_product_loss_id)
        self.assertFalse(charge.tax_ids)
        self.assertEqual(charge.tax_treatment, "compensation")
        self.assertEqual(
            self.gen.with_context(
                location=self.warehouse.rental_out_location_id.id
            ).qty_available,
            0,
        )

    def test_t16_loss_sale_of_goods(self):
        """T16 variant (R20, R26): under L4 sale_of_goods, a done move of 1
        GEN from Rental Out to Customers instead of a scrap; the charge is
        invoiced on GEN itself with GEN's sale taxes."""
        tax = self.env["account.tax"].create(
            {
                "name": "ITBIS ficticio 18%",
                "amount": 18.0,
                "type_tax_use": "sale",
                "company_id": self.company.id,
            }
        )
        self.gen.taxes_id = [Command.set(tax.ids)]
        self._choose_legal_settings(self.company, loss="sale_of_goods")
        order, rental = self._rental_ra()
        wizard = self._return_one_then_lose_one(order)
        self._confirm_wizard(wizard, "2027-03-05 10:00")
        loss = rental.loss_ids
        self.assertFalse(loss.scrap_id)
        self.assertEqual(loss.move_id.state, "done")
        self.assertEqual(
            loss.move_id.location_id, self.warehouse.rental_out_location_id
        )
        self.assertEqual(loss.move_id.location_dest_id.usage, "customer")
        self.assertEqual(loss.move_id.origin, order.name)
        charge = rental.charge_ids
        self.assertEqual(charge.product_id, self.gen)
        self.assertEqual(charge.tax_ids, tax)
        charge.with_user(self.user_mgr).action_confirm()
        with freeze_time(local("2027-03-06 10:00")):
            charge.with_user(self.user_mgr).action_invoice()
        line = charge.invoice_line_id
        self.assertEqual(line.product_id, self.gen)
        self.assertEqual(line.tax_ids, tax)
        self.assertEqual(line.move_id.amount_total, 70800.0)

    def _check_loss_ends_rental(self):
        """`sale.rental.state`, which sale_rental's own reminder before the end
        date reads, also counts lost items as accounted for."""
        order, rental = self._rental_ra()
        self.assertEqual(rental.state, "out")
        wizard = self._return_one_then_lose_one(order)
        self.assertEqual(rental.state, "out")
        self._confirm_wizard(wizard, "2027-03-05 10:00")
        self.assertEqual(rental.return_status, "closed_loss")
        self.assertEqual(rental.state, "in")

    def test_loss_ends_rental_compensation(self):
        """R12, R20: a rental whose last item is lost is no longer out."""
        self._check_loss_ends_rental()

    def test_loss_ends_rental_sale_of_goods(self):
        """R12, R20: the same when the loss is a sale of the item."""
        self._choose_legal_settings(self.company, loss="sale_of_goods")
        self._check_loss_ends_rental()

    def test_loss_before_return(self):
        """R12: an item lost first and the other returned later: both count."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-02 10:00", user=self.user_sal)
        wizard.line_ids.qty_lost = 1
        self._confirm_wizard(wizard, "2027-03-02 10:00")
        self.assertEqual((rental.qty_lost, rental.qty_pending), (1, 1))
        self.assertEqual(rental.state, "out")
        wizard = self._return_wizard(order, "2027-03-03 17:00")
        wizard.line_ids.qty_good = 1
        self._confirm_wizard(wizard, "2027-03-03 17:00")
        self.assertEqual((rental.qty_returned, rental.qty_pending), (1, 0))
        self.assertEqual(rental.return_status, "closed_loss")
        self.assertEqual(rental.state, "in")

    def test_t16_loss_needs_l4(self):
        """R30: declaring a loss needs L4."""
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_loss": False}
        )
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-05 10:00")
        wizard.line_ids.qty_lost = 1
        with self.assertRaisesRegex(UserError, "Losses"):
            self._confirm_wizard(wizard, "2027-03-05 10:00")
        self.assertEqual(rental.qty_pending, 2)

    def test_r14_loss_amount_other_than_default_needs_reason(self):
        """R14: a loss amount other than the replacement value needs a
        reason."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-05 10:00")
        wizard.line_ids.write({"qty_lost": 1, "loss_amount": 45000.0})
        with self.assertRaisesRegex(UserError, "reason"):
            self._confirm_wizard(wizard, "2027-03-05 10:00")
        wizard.line_ids.loss_reason = "Equipo con diez años de uso"
        self._confirm_wizard(wizard, "2027-03-05 10:00")
        self.assertEqual(rental.charge_ids.amount, 45000.0)
        self.assertEqual(rental.qty_pending, 1)
        # R20 step 1: the open return move was split, the rest still awaited.
        self.assertEqual(rental._rental_open_return_moves().product_uom_qty, 1)

    def test_t16_sold_while_out(self):
        """T16 variant sale (R12): the late GEN is sold by an order confirmed
        at 03-05 10:00: 1 sold, nothing pending, and no loss charge."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 17:00")
        wizard.line_ids.qty_good = 1
        self._confirm_wizard(wizard, "2027-03-03 17:00")
        # sale_rental sells the whole rented quantity only; here the second
        # rental of 1 GEN shows the sold quantity.
        order_c = self._rental_order(rental_qty=1)
        self._deliver(order_c, "2027-03-01 09:00")
        rental_c = self._rental(order_c)
        with freeze_time(local("2027-03-05 10:00")):
            sale = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.gen.id,
                                "product_uom_qty": 1,
                                "price_unit": 55000.0,
                                "sell_rental_id": rental_c.id,
                            }
                        )
                    ],
                }
            )
            sale.action_confirm()
        self.assertEqual(rental_c.qty_sold, 1)
        self.assertEqual(rental_c.qty_pending, 0)
        self.assertFalse(rental_c.charge_ids)
