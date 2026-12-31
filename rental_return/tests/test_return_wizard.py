# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestReturnWizard(RentalReturnCommon):
    def test_t3_back_on_time(self):
        """T3 (R14): U-SAL returns 2 GEN in good condition at 03-03 19:30.
        RA has 2 returned, 0 pending, status "Returned"; the return transfer
        is done at 2027-03-03 23:30 UTC; no charge exists (this module creates
        no late fee)."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 19:30", user=self.user_sal)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.qty_pending, 2)
        self.assertEqual(wizard.line_ids.qty_delivered, 2)
        self.assertFalse(wizard.show_late_fee)
        wizard.line_ids.qty_good = 2
        picking = self._open_return_pickings(rental)
        self._confirm_wizard(wizard, "2027-03-03 19:30")
        self.assertEqual(rental.qty_returned, 2)
        self.assertEqual(rental.qty_pending, 0)
        self.assertEqual(rental.return_status, "returned")
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.date_done, datetime(2027, 3, 3, 23, 30))
        self.assertEqual(set(picking.move_ids.mapped("date")), {picking.date_done})
        self.assertFalse(
            self.env["rental.charge"].search([("order_id", "=", order.id)])
        )
        # R14 step 5: one message on the order
        self.assertIn("Generador eléctrico 5 kW", order.message_ids[0].body)

    def test_t5_partial_return_then_inventory(self):
        """T5 (R11, R12, R14): 1 GEN returned with the wizard at 03-04 10:00:
        "Partly returned", 1 pending, a backorder return transfer for 1. The
        second GEN is returned by validating the backorder in Inventory at
        03-07 09:00. Each validated transfer is one return event, given to
        the late-fee extension point with its quantity and moment."""
        order, rental = self._rental_ra()
        events = []
        Rental = type(self.env["sale.rental"])
        original = Rental._rental_return_on_return_event

        def record(rental_self, picking, qty, moment):
            events.append((rental_self, picking, qty, moment))
            return original(rental_self, picking, qty, moment)

        with patch.object(Rental, "_rental_return_on_return_event", record):
            wizard = self._return_wizard(order, "2027-03-04 10:00")
            wizard.line_ids.qty_good = 1
            first = self._open_return_pickings(rental)
            self._confirm_wizard(wizard, "2027-03-04 10:00")
            self.assertEqual(rental.return_status, "partial")
            self.assertEqual(rental.qty_pending, 1)
            self.assertEqual(rental.qty_returned, 1)
            self.assertEqual(first.state, "done")
            backorder = self._open_return_pickings(rental)
            self.assertEqual(len(backorder), 1)
            self.assertEqual(backorder.backorder_id, first)
            self.assertEqual(backorder.move_ids.product_uom_qty, 1)
            # The backorder's move keeps its link to the outgoing move (R11).
            self.assertTrue(backorder.move_ids.move_orig_ids)
            self._validate_in_inventory(backorder, "2027-03-07 09:00")
        self.assertEqual(rental.qty_returned, 2)
        self.assertEqual(rental.qty_pending, 0)
        self.assertEqual(rental.return_status, "returned")
        self.assertEqual(
            [(e[0], e[1], e[2], e[3]) for e in events],
            [
                (rental, first, 1.0, datetime(2027, 3, 4, 14, 0)),
                (rental, backorder, 1.0, datetime(2027, 3, 7, 13, 0)),
            ],
        )

    def test_t10_cancel_creates_nothing(self):
        """T10 (R14): opening the wizard and cancelling it changes nothing."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-04 10:00")
        wizard.line_ids.qty_good = 2
        self.assertEqual(rental.qty_pending, 2)
        self.assertEqual(self._open_return_pickings(rental).state, "assigned")
        self.assertFalse(
            self.env["rental.charge"].search([("order_id", "=", order.id)])
        )

    def test_r14_checks(self):
        """R14: no more than pending; not in the future; not before the
        delivery; at least one quantity."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-04 10:00")
        with self.assertRaisesRegex(UserError, "Enter the quantities"):
            self._confirm_wizard(wizard, "2027-03-04 10:00")
        wizard.line_ids.write({"qty_good": 2, "qty_damaged": 1})
        with self.assertRaisesRegex(UserError, "only 2 item"):
            self._confirm_wizard(wizard, "2027-03-04 10:00")
        wizard.line_ids.write({"qty_good": 2, "qty_damaged": 0})
        wizard.moment = local("2027-03-05 10:00")
        with self.assertRaisesRegex(UserError, "future"):
            self._confirm_wizard(wizard, "2027-03-04 10:00")
        wizard.moment = local("2027-03-01 08:00")
        with self.assertRaisesRegex(UserError, "before the delivery"):
            self._confirm_wizard(wizard, "2027-03-04 10:00")
        self.assertEqual(rental.qty_pending, 2)

    def test_t15_damage(self):
        """T15 (R14, R19, R22): with the damaged-items location DAÑ, 1 GEN good
        and 1 damaged (3,500.00, "Panel de control roto") at 03-03 16:00: a
        damage charge of 3,500.00 "To review" and a done internal transfer of
        1 GEN from Rental In to DAÑ."""
        damaged = self.env["stock.location"].create(
            {
                "name": "Dañados",
                "location_id": self.warehouse.rental_view_location_id.id,
                "usage": "internal",
                "company_id": self.company.id,
            }
        )
        self.warehouse.rental_damaged_location_id = damaged
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 16:00", user=self.user_sal)
        wizard.line_ids.write(
            {
                "qty_good": 1,
                "qty_damaged": 1,
                "damage_amount": 3500.0,
                "damage_reason": "Panel de control roto",
            }
        )
        event = self._open_return_pickings(rental)
        self._confirm_wizard(wizard, "2027-03-03 16:00")
        charge = self.env["rental.charge"].search([("order_id", "=", order.id)])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.kind, "damage")
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.amount, 3500.0)
        self.assertEqual(charge.amount_computed, 3500.0)
        self.assertEqual(charge.quantity, 1)
        self.assertEqual(charge.picking_id, event)
        self.assertEqual(charge.partner_id, order.partner_invoice_id)
        self.assertEqual(charge.currency_id, order.currency_id)
        self.assertEqual(charge.tax_treatment, "service")
        self.assertEqual(
            charge.product_id, self.company.rental_charge_product_damage_id
        )
        self.assertIn("Panel de control roto", charge.description)
        self.assertEqual(rental.qty_returned, 2)
        internal = self.env["stock.move"].search(
            [
                ("location_id", "=", self.warehouse.rental_in_location_id.id),
                ("location_dest_id", "=", damaged.id),
            ]
        )
        self.assertEqual(internal.state, "done")
        self.assertEqual(internal.quantity, 1)
        self.assertEqual(internal.product_id, self.gen)

    def test_t15_damage_needs_l3(self):
        """T15 (R30): with L3 empty, the wizard refuses with R30's message
        naming "Damage charges", and nothing is returned."""
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_damage": False}
        )
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 16:00")
        wizard.line_ids.write(
            {
                "qty_good": 1,
                "qty_damaged": 1,
                "damage_amount": 3500.0,
                "damage_reason": "Panel de control roto",
            }
        )
        with self.assertRaisesRegex(UserError, "Damage charges.*" + self.company.name):
            self._confirm_wizard(wizard, "2027-03-03 16:00")
        self.assertEqual(rental.qty_pending, 2)

    def test_r14_damage_needs_reason(self):
        """R14: damaged items need a reason."""
        order, _rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 16:00")
        wizard.line_ids.write({"qty_damaged": 1, "damage_amount": 100.0})
        with self.assertRaisesRegex(UserError, "reason"):
            self._confirm_wizard(wizard, "2027-03-03 16:00")

    def test_r14_tracked_products_open_the_transfer(self):
        """R14: for products tracked by lot, the button opens the return
        transfer; "Record damage or loss" opens the wizard without the
        returned column."""
        self.gen.tracking = "lot"
        lot = self.env["stock.lot"].create(
            {
                "name": "LOTE-FICTICIO-1",
                "product_id": self.gen.id,
                "company_id": self.company.id,
            }
        )
        self.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": self.gen.id,
                "inventory_quantity": 12,
                "lot_id": lot.id,
                "location_id": self.warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()
        order, rental = self._rental_ra()
        self.assertTrue(rental.is_tracked)
        action = order.action_rental_return()
        self.assertEqual(action["res_model"], "stock.picking")
        self.assertEqual(action["res_id"], self._open_return_pickings(rental).id)
        action = order.action_rental_damage_loss()
        self.assertEqual(action["res_model"], "rental.return.wizard")
        self.assertEqual(action["context"]["default_mode"], "damage_loss")

    def test_r11_date_done_correction(self):
        """R11: the moment of a return may be corrected while no charge of
        the event is confirmed; the late-fee extension point is told. Once a
        charge is confirmed, the correction is refused."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 16:00")
        wizard.line_ids.write(
            {
                "qty_good": 1,
                "qty_damaged": 1,
                "damage_amount": 3500.0,
                "damage_reason": "Panel de control roto",
            }
        )
        picking = self._open_return_pickings(rental)
        self._confirm_wizard(wizard, "2027-03-03 16:00")
        calls = []
        Rental = type(self.env["sale.rental"])
        with patch.object(
            Rental,
            "_rental_return_on_event_moment_change",
            lambda rentals, pick: calls.append((rentals, pick)),
        ):
            picking.date_done = local("2027-03-03 15:00")
        self.assertEqual(calls, [(rental, picking)])
        charge = self.env["rental.charge"].search([("order_id", "=", order.id)])
        charge.with_user(self.user_mgr).action_confirm()
        with self.assertRaisesRegex(UserError, "confirmed charges"):
            picking.date_done = local("2027-03-03 14:00")

    def test_r14_two_rentals_one_transfer(self):
        """R14 step 1: an order with two rentals; returning one of them
        validates only its items, the other stays on a backorder."""
        order = self._rental_order(
            extra_lines=[
                Command.create(
                    {
                        "product_id": self.s_scaffold.id,
                        "rental": True,
                        "rental_type": "new_rental",
                        "rental_qty": 3,
                        "start_date": "2027-03-01",
                        "end_date": "2027-03-03",
                        "product_uom_qty": 9,
                    }
                )
            ]
        )
        self._deliver(order, "2027-03-01 09:00")
        rentals = self._rental(order)
        gen_rental = rentals.filtered(lambda r: r.rented_product_id == self.gen)
        scaffold_rental = rentals - gen_rental
        wizard = self._return_wizard(order, "2027-03-03 12:00")
        self.assertEqual(len(wizard.line_ids), 2)
        wizard.line_ids.filtered(lambda line: line.rental_id == gen_rental).qty_good = 2
        self._confirm_wizard(wizard, "2027-03-03 12:00")
        self.assertEqual(gen_rental.qty_pending, 0)
        self.assertEqual(scaffold_rental.qty_pending, 3)
        self.assertEqual(scaffold_rental.qty_returned, 0)
        with freeze_time(local("2027-03-03 12:00")):
            self.assertTrue(scaffold_rental._rental_open_return_moves())
