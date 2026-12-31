# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo.tests import freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestDueMoment(RentalReturnCommon):
    def test_t1_due_moment(self):
        """T1 (R10): RA is due 2027-03-03 22:00 UTC; with the cut-off at 23.99
        2027-03-04 03:59 UTC; in UTC at 18:00, 2027-03-03 18:00 UTC."""
        _order, rental = self._rental_ra(deliver=False)
        self.assertEqual(rental.due_at, datetime(2027, 3, 3, 22, 0))
        self.company.rental_return_cutoff = 23.99
        self.assertEqual(rental.due_at, datetime(2027, 3, 4, 3, 59))
        self.company.write({"rental_return_cutoff": 18.0, "rental_tz": "UTC"})
        self.assertEqual(rental.due_at, datetime(2027, 3, 3, 18, 0))

    def test_r10_zone_defaults_to_company_zone(self):
        """R10: the rental zone defaults to the company partner's zone, else
        UTC."""
        company = self.env["res.company"].create({"name": "Otra Ficticia SRL"})
        self.assertEqual(company.rental_tz, "UTC")
        partner = self.env["res.partner"].create(
            {"name": "Ficticia Zona SRL", "tz": "America/Santo_Domingo"}
        )
        company = self.env["res.company"].create(
            {"name": "Ficticia Zona SRL", "partner_id": partner.id}
        )
        self.assertEqual(company.rental_tz, "America/Santo_Domingo")
        self.assertEqual(company.rental_return_cutoff, 18.0)

    def test_r10_no_end_date_never_overdue(self):
        """R10: a rental without an end date has no due moment."""
        _order, rental = self._rental_ra()
        self.assertFalse(rental._rental_due_at_for(False))
        with freeze_time(local("2027-04-01 10:00")):
            draft = self.env["sale.rental"].new({"qty_pending": 2.0})
            self.assertFalse(draft.due_at)
            self.assertFalse(draft.is_overdue)

    def test_r12_quantities_and_status(self):
        """R12: quantities and return status before and after delivery."""
        order, rental = self._rental_ra(deliver=False)
        self.assertEqual(rental.return_status, "not_delivered")
        self.assertEqual(rental.qty_pending, 0)
        self._deliver(order, "2027-03-01 09:00")
        self.assertEqual(rental.qty_delivered_rental, 2)
        self.assertEqual(rental.qty_pending, 2)
        self.assertEqual(rental.return_status, "out")

    def test_r12_cancelled(self):
        """R12: a cancelled rental has the status "Cancelled"."""
        order, rental = self._rental_ra(deliver=False)
        order._action_cancel()
        self.assertEqual(rental.return_status, "cancel")

    def test_t2_overdue_list(self):
        """T2 (R12, R13, R15): at 03-03 17:00 "Overdue" is empty and "Due
        today" shows RA; at 03-04 08:00 "Overdue" shows RB first (38 h, 1.6
        days, 10 pending), then RA (14 h, 0.6 days, 2 pending)."""
        _order_a, rental_a = self._rental_ra()
        order_b = self._rental_order(
            service=self.s_scaffold, rental_qty=10, start="2027-03-01", end="2027-03-02"
        )
        self._deliver(order_b, "2027-03-01 08:00")
        rental_b = self._rental(order_b)
        Rental = self.env["sale.rental"]
        mine = [("id", "in", (rental_a | rental_b).ids)]
        with freeze_time(local("2027-03-03 17:00")):
            self.assertEqual(
                Rental.search(mine + [("is_overdue", "=", True)]), rental_b
            )
            self.assertEqual(
                Rental.search(mine + [("is_due_today", "=", True)]), rental_a
            )
            self.assertIn(rental_a, Rental.search(mine + [("is_due_soon", "=", True)]))
        with freeze_time(local("2027-03-04 08:00")):
            overdue = Rental.search(
                [("qty_pending", ">", 0), ("is_overdue", "=", True)] + mine,
                order="due_at asc",
            )
            self.assertEqual(overdue.ids, [rental_b.id, rental_a.id])
            overdue.invalidate_recordset(["late_hours", "late_days", "is_overdue"])
            self.assertEqual(rental_b.late_hours, 38.0)
            self.assertEqual(rental_b.late_days, 1.6)
            self.assertEqual(rental_b.qty_pending, 10)
            self.assertEqual(rental_a.late_hours, 14.0)
            self.assertEqual(rental_a.late_days, 0.6)
            self.assertEqual(rental_a.qty_pending, 2)
            self.assertFalse(Rental.search(mine + [("is_due_today", "=", True)]))
            self.assertFalse(Rental.search(mine + [("is_overdue", "=", False)]))

    def test_r13_not_overdue_once_returned(self):
        """R13: a rental with nothing pending is not overdue."""
        _order, rental = self._rental_ra()
        picking = self._open_return_pickings(rental)
        self._validate_in_inventory(picking, "2027-03-05 10:00")
        with freeze_time(local("2027-03-06 10:00")):
            rental.invalidate_recordset(["is_overdue"])
            self.assertEqual(rental.qty_pending, 0)
            self.assertFalse(rental.is_overdue)
            self.assertNotIn(
                rental, self.env["sale.rental"].search([("is_overdue", "=", True)])
            )
