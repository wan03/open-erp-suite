# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date

from odoo.tests import Form, freeze_time, tagged

from .common import RentalLateFeeCommon, local


@tagged("post_install", "-at_install")
class TestRecompute(RentalLateFeeCommon):
    """R79: draft late-fee charges follow the due moment and the moment of
    their return event."""

    def _extend(self, rental, end_date, moment):
        with freeze_time(local(moment)):
            action = rental.action_rental_extend()
            wizard = Form(
                self.env["rental.extend.wizard"].with_context(**action["context"])
            )
            wizard.end_date = end_date
            result = wizard.save().action_create_quotation()
        return self.env["sale.order"].browse(result["res_id"])

    def test_t13_extension_after_due_date(self):
        """T13 (R18, R79): 1 GEN back at 03-04 10:00 (800.00, to review).
        At 03-05 10:00 the rental is extended to 03-06 (9,000.00): once
        confirmed, the new due moment is 03-06 18:00, the draft charge is
        deleted and RA is no longer overdue. The other GEN, back at 03-07
        09:00, is 15 h late: 800.00, with a cap per item of 4,500.00 (50 % ×
        18,000.00 / 2)."""
        order, rental = self._rental_ra()
        first = self._return(order, "2027-03-04 10:00", good=1)
        self.assertEqual(first.amount, 800.0)
        quotation = self._extend(rental, date(2027, 3, 6), "2027-03-05 10:00")
        self.assertEqual(quotation.order_line.price_subtotal, 9000.0)
        with freeze_time(local("2027-03-05 10:00")):
            quotation.action_confirm()
            self.assertEqual(rental.due_at, local("2027-03-06 18:00"))
            self.assertFalse(first.exists())
            rental.invalidate_recordset(["is_overdue"])
            self.assertFalse(rental.is_overdue)
            self.assertEqual(self._estimate(rental, "2027-03-05 10:00"), 0.0)
        second = self._return(order, "2027-03-07 09:00")
        self.assertEqual(second.late_due_at, local("2027-03-06 18:00"))
        self.assertEqual(second.late_seconds, 15 * 3600)
        self.assertEqual(second.late_periods, 1)
        self.assertEqual(second.late_cap_per_item, 4500.0)
        self.assertEqual(second.amount, 800.0)
        self.assertEqual(self._late_charges(rental), second)

    def _lose_one(self, moment="2027-03-05 10:00"):
        """RA with 1 GEN declared lost at ``moment``. rental_base refuses
        "Update Times" once a return transfer is done, so the event here is a
        loss declaration (R20), whose late fee runs until the declaration."""
        order, rental = self._rental_ra()
        charge = self._return(order, moment, good=0, lost=1)
        self.assertEqual(charge.loss_id, rental.loss_ids)
        return order, rental, charge

    def test_r79_update_times(self):
        """R79: rental_base's "Update Times" moving the end date to 03-04
        recomputes the draft charge of the loss declared at 03-05 10:00: 16 h,
        1 period, 800.00 instead of 1,600.00. Moving it to 03-06 makes the
        declaration on time: the charge is deleted."""
        _order, rental, charge = self._lose_one()
        self.assertEqual(charge.amount, 1600.0)
        rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-04")
        self.assertEqual(rental.due_at, local("2027-03-04 18:00"))
        self.assertTrue(charge.exists())
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.late_due_at, local("2027-03-04 18:00"))
        self.assertEqual(charge.late_seconds, 16 * 3600)
        self.assertEqual(charge.late_periods, 1)
        self.assertEqual(charge.amount, 800.0)
        self.assertEqual(charge.amount_computed, 800.0)
        self.assertIn("1 day(s)", charge.description)
        self.assertIn("04/03/2027 18:00", charge.description)
        rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-06")
        self.assertFalse(charge.exists())

    def test_r79_confirmed_charges_left_alone(self):
        """R79: a confirmed late-fee charge is not recomputed; the order
        shows a warning that lists it, until the due moment is back."""
        order, rental, charge = self._lose_one()
        charge.with_user(self.user_mgr).action_confirm()
        self.assertFalse(order.rental_late_fee_warning)
        rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-04")
        self.assertEqual(charge.state, "confirmed")
        self.assertEqual(charge.amount, 1600.0)
        order.invalidate_recordset(["rental_late_fee_warning"])
        self.assertIn(charge.description, order.rental_late_fee_warning)
        rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-03")
        order.invalidate_recordset(["rental_late_fee_warning"])
        self.assertFalse(order.rental_late_fee_warning)

    def test_r11_r79_return_moment_corrected(self):
        """R11, R79: the moment of a return validated in Inventory is
        corrected on the transfer: its draft charge is recomputed (38 h,
        3,200.00), deleted when the new moment is within the grace, and
        created again when it is late again."""
        order, rental = self._rental_ra()
        picking = self._open_return_pickings(rental)
        self._validate_in_inventory(picking, "2027-03-04 10:00")
        charge = self._late_charges(rental)
        self.assertEqual(charge.amount, 1600.0)
        with freeze_time(local("2027-03-06 10:00")):
            picking.date_done = local("2027-03-05 08:00")
        self.assertEqual(charge.late_returned_at, local("2027-03-05 08:00"))
        self.assertEqual(charge.late_periods, 2)
        self.assertEqual(charge.amount, 3200.0)
        with freeze_time(local("2027-03-06 10:00")):
            picking.date_done = local("2027-03-03 19:00")
        self.assertFalse(charge.exists())
        self.assertFalse(self._late_charges(rental))
        with freeze_time(local("2027-03-06 10:00")):
            picking.date_done = local("2027-03-04 10:00")
        again = self._late_charges(rental)
        self.assertEqual(again.picking_id, picking)
        self.assertEqual(again.quantity, 2)
        self.assertEqual(again.amount, 1600.0)

    def test_r79_waived_charge_left_alone(self):
        """R79: only charges to review are recomputed: a waived one stays."""
        _order, rental, charge = self._lose_one()
        charge.with_user(self.user_mgr)._rental_waive(
            "full", "goodwill", "Primer retraso del cliente"
        )
        rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-06")
        self.assertTrue(charge.exists())
        self.assertEqual(charge.state, "waived")
        self.assertEqual(charge.amount_original, 1600.0)
