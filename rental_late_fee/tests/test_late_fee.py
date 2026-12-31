# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from .common import RentalLateFeeCommon, local


@tagged("post_install", "-at_install")
class TestLateFee(RentalLateFeeCommon):
    """The worked amounts of the spec (T2 to T8, T10), to the cent, and the
    edges of R70 and R71."""

    def test_t2_estimate_in_overdue_list(self):
        """T2 (R76, R15): at 03-04 08:00, RA (2 GEN, 14 h late) shows an
        estimated charge to date of 1,600.00 under LP-DAY."""
        _order, rental = self._rental_ra()
        self.assertEqual(self._estimate(rental, "2027-03-03 17:00"), 0.0)
        self.assertEqual(self._estimate(rental, "2027-03-04 08:00"), 1600.0)
        with freeze_time(local("2027-03-04 08:00")):
            rows = self.env["sale.rental"].search_read(
                [("is_overdue", "=", True), ("id", "=", rental.id)],
                ["late_fee_estimate"],
            )
        self.assertEqual(rows[0]["late_fee_estimate"], 1600.0)

    def test_t3_back_within_grace(self):
        """T3 (R14, R70): 2 GEN back at 03-03 19:30, within LP-DAY's 2 h of
        tolerance: the wizard shows 0.00 and no charge is created."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 19:30")
        wizard.line_ids.qty_good = 2
        self.assertTrue(wizard.show_late_fee)
        self.assertEqual(wizard.line_ids.late_fee_estimate, 0.0)
        self._confirm_wizard(wizard, "2027-03-03 19:30")
        self.assertEqual(rental.return_status, "returned")
        self.assertFalse(rental.charge_ids)

    def test_t4_late_by_one_day(self):
        """T4 (R14, R70 to R75): 2 GEN back at 03-04 10:00. The wizard shows
        1,600.00; then one late-fee charge "To review" of 1,600.00: LP-DAY
        from the category "Equipos de energía", 16 h 0 min late, 1 period,
        rate 800.00, 2 items, cap per item 2,250.00 not applied, and the
        description of R74."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-04 10:00")
        wizard.line_ids.qty_good = 2
        self.assertEqual(wizard.line_ids.late_fee_estimate, 1600.0)
        self.assertEqual(
            wizard.line_ids.late_fee_policy,
            "Generadores por día (from the category Equipos de energía)",
        )
        self._confirm_wizard(wizard, "2027-03-04 10:00")
        charge = self._late_charges(rental)
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.amount, 1600.0)
        self.assertEqual(charge.amount_computed, 1600.0)
        self.assertEqual(charge.late_policy_id, self.lp_day)
        self.assertEqual(charge.late_policy_origin, "category")
        self.assertEqual(charge.late_policy_categ_id, self.categ_power)
        self.assertEqual(
            charge.late_policy_origin_label, "from the category Equipos de energía"
        )
        self.assertEqual(charge.late_due_at, local("2027-03-03 18:00"))
        self.assertEqual(charge.late_returned_at, local("2027-03-04 10:00"))
        self.assertEqual(charge.late_seconds, 16 * 3600)
        self.assertEqual(charge.late_duration, "16 h 0 min")
        self.assertEqual(charge.late_periods, 1)
        self.assertEqual(charge.late_period, "day")
        self.assertEqual(charge.late_rate, 800.0)
        self.assertEqual(charge.late_grace_hours, 2.0)
        self.assertEqual(charge.late_grace_mode, "tolerance")
        self.assertEqual(charge.quantity, 2)
        self.assertEqual(charge.late_cap_per_item, 2250.0)
        self.assertFalse(charge.late_cap_applied)
        self.assertEqual(charge.picking_id.date_done, local("2027-03-04 10:00"))
        self.assertEqual(charge.product_id, self.company.rental_charge_product_late_id)
        self.assertEqual(
            charge.description,
            "Late return charge — Generador eléctrico 5 kW: 2 item(s), 1 day(s) "
            "late (due 03/03/2027 18:00, returned 04/03/2027 10:00)",
        )
        # R74: the details keep every step of the computation
        for text in (
            "Generadores por día",
            "03/03/2027 18:00",
            "04/03/2027 10:00",
            "16 h 0 min",
            "800.00",
            "2,250.00",
            "1,600.00",
        ):
            self.assertIn(text, charge.details)
        # R14 step 5: the order's message lists the charge
        self.assertIn(charge.description, order.message_ids[0].body)

    def test_t5_partial_return_and_cap(self):
        """T5 (R11, R12, R72, R73): 1 GEN back at 03-04 10:00 through the
        wizard: 800.00. The other comes back at 03-07 09:00 by validating the
        backorder in Inventory: 87 h, 4 periods, 3,200.00 capped at 2,250.00.
        Total 3,050.00."""
        order, rental = self._rental_ra()
        first = self._return(order, "2027-03-04 10:00", good=1)
        self.assertEqual(first.amount, 800.0)
        self.assertEqual(first.quantity, 1)
        self.assertEqual(rental.return_status, "partial")
        self.assertEqual(rental.qty_pending, 1)
        backorder = self._open_return_pickings(rental)
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.move_ids.product_uom_qty, 1)
        self._validate_in_inventory(backorder, "2027-03-07 09:00")
        second = self._late_charges(rental) - first
        self.assertEqual(len(second), 1)
        self.assertEqual(second.picking_id, backorder)
        self.assertEqual(second.late_seconds, 87 * 3600)
        self.assertEqual(second.late_periods, 4)
        self.assertEqual(second.late_cap_per_item, 2250.0)
        self.assertTrue(second.late_cap_applied)
        self.assertEqual(second.amount, 2250.0)
        self.assertEqual(sum(self._late_charges(rental).mapped("amount")), 3050.0)

    def test_t6_hourly_grace_deducted_cap(self):
        """T6 (R70, R71, R72): RB, 10 AND back at 03-02 21:20: 3 h 20 min −
        1 h = 2 h 20 min, 3 periods, 300.00 per item, 3,000.00."""
        order, rental = self._rental_rb()
        charge = self._return(order, "2027-03-02 21:20")
        self.assertEqual(charge.late_seconds, 3 * 3600 + 20 * 60)
        self.assertEqual(charge.late_periods, 3)
        self.assertEqual(charge.late_cap_per_item, 1000.0)
        self.assertFalse(charge.late_cap_applied)
        self.assertEqual(charge.amount, 3000.0)

    def test_t6_hourly_tolerance(self):
        """T6 (R70): with LP-HOUR set to tolerance, the same return counts
        the whole lateness: 4 periods, 4,000.00."""
        self.lp_hour.grace_mode = "tolerance"
        order, _rental = self._rental_rb()
        charge = self._return(order, "2027-03-02 21:20")
        self.assertEqual(charge.late_periods, 4)
        self.assertEqual(charge.amount, 4000.0)

    def test_t6_hourly_capped(self):
        """T6 (R72): deducted again, back at 03-03 08:00: 13 h, 1,300.00 per
        item, capped at 1,000.00: 10,000.00."""
        order, _rental = self._rental_rb()
        charge = self._return(order, "2027-03-03 08:00")
        self.assertEqual(charge.late_periods, 13)
        self.assertTrue(charge.late_cap_applied)
        self.assertEqual(charge.amount, 10000.0)

    def test_t7_exact_periods(self):
        """T7 (R71): LP-DAY exact, RA back at 03-04 10:00: 16 / 24 = 0.67
        periods, 536.00 per item, 1,072.00."""
        self.lp_day.rounding = "exact"
        order, _rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(charge.late_periods, 0.67)
        self.assertEqual(charge.amount, 1072.0)
        self.assertIn("0.67 day(s)", charge.description)

    def test_t7_exact_month_refused(self):
        """T7 (R65): exact fractions of months are refused."""
        with self.assertRaises(ValidationError):
            self.lp_day.write({"rounding": "exact", "period": "month"})

    def _month_policy(self):
        """T8: LP-MONTH (month, 10,000.00, no grace, started, no cap) on the
        product GEN."""
        policy = self.env["rental.late.fee.policy"].create(
            {
                "name": "Generadores por mes",
                "company_id": self.company.id,
                "period": "month",
                "rate": 10000.0,
            }
        )
        self.gen.product_tmpl_id.with_company(
            self.company
        ).rental_late_fee_policy_id = policy
        return policy

    def _rental_rc(self):
        """RC: 1 GEN, 2027-01-01 -> 2027-01-31 (46,500.00), due 01-31
        18:00."""
        order = self._rental_order(
            rental_qty=1,
            start="2027-01-01",
            end="2027-01-31",
            confirm_at="2026-12-28 10:00",
        )
        self._deliver(order, "2027-01-01 09:00")
        rental = self._rental(order)
        self.assertEqual(rental.start_order_line_id.price_subtotal, 46500.0)
        return order, rental

    def test_t8_months(self):
        """T8 (R71): RC back at 03-01 12:00. 2027-02-28 18:00 < return <=
        2027-03-31 18:00: 2 periods, 20,000.00."""
        policy = self._month_policy()
        order, _rental = self._rental_rc()
        charge = self._return(order, "2027-03-01 12:00")
        self.assertEqual(charge.late_policy_id, policy)
        self.assertEqual(charge.late_policy_origin, "product")
        self.assertEqual(charge.late_periods, 2)
        self.assertEqual(charge.amount, 20000.0)
        self.assertIn("2 month(s)", charge.description)

    def test_r71_month_end_edges(self):
        """R71: months are added to the start in the rental zone (01-31
        18:00 + 1 month = 02-28 18:00): back at 02-28 18:00 is 1 period, one
        minute later 2 periods."""
        self._month_policy()
        order, rental = self._rental_rc()
        self.assertEqual(self._return(order, "2027-02-28 18:00").late_periods, 1)
        order, rental = self._rental_rc()
        charge = self._return(order, "2027-02-28 18:01")
        self.assertEqual(charge.late_periods, 2)
        self.assertEqual(charge.amount, 20000.0)

    def test_r70_exactly_at_due_moment_and_one_minute_after(self):
        """R70: without grace, a return exactly at the due moment is not
        late; one minute after counts one started day."""
        self.lp_day.grace_hours = 0.0
        order, rental = self._rental_ra()
        self.assertFalse(self._return(order, "2027-03-03 18:00"))
        self.assertFalse(rental.charge_ids)
        order, rental = self._rental_ra()
        charge = self._return(order, "2027-03-03 18:01")
        self.assertEqual(charge.late_seconds, 60)
        self.assertEqual(charge.late_periods, 1)
        self.assertEqual(charge.amount, 1600.0)

    def test_r70_end_of_tolerance(self):
        """R70 tolerance: back at the end of LP-DAY's 2 h grace pays
        nothing; one minute later the whole lateness counts."""
        order, rental = self._rental_ra()
        self.assertFalse(self._return(order, "2027-03-03 20:00"))
        order, rental = self._rental_ra()
        charge = self._return(order, "2027-03-03 20:01")
        self.assertEqual(charge.late_seconds, 2 * 3600 + 60)
        self.assertEqual(charge.late_periods, 1)
        self.assertEqual(charge.amount, 1600.0)

    def test_r70_end_of_deducted_grace(self):
        """R70 deducted: RB back at the end of LP-HOUR's 1 h grace pays
        nothing; one minute later 1 minute counts, 1 started hour, 1,000.00
        for 10 items."""
        order, _rental = self._rental_rb()
        self.assertFalse(self._return(order, "2027-03-02 19:00"))
        order, _rental = self._rental_rb()
        charge = self._return(order, "2027-03-02 19:01")
        self.assertEqual(charge.late_periods, 1)
        self.assertEqual(charge.amount, 1000.0)

    def test_r71_days_across_month_end(self):
        """R71: days are 24-hour periods from the due moment, not calendar
        days. Due 02-28 18:00, back 03-01 17:00 (23 h, two dates later in
        the next month): 1 period; back 03-01 19:00 (25 h): 2 periods."""
        for moment, periods, amount in (
            ("2027-03-01 17:00", 1, 1600.0),
            ("2027-03-01 19:00", 2, 3200.0),
        ):
            order = self._rental_order(start="2027-02-26", end="2027-02-28")
            self._deliver(order, "2027-02-26 09:00")
            self.assertEqual(self._rental(order).due_at, local("2027-02-28 18:00"))
            charge = self._return(order, moment)
            self.assertEqual(charge.late_periods, periods, moment)
            self.assertEqual(charge.amount, amount, moment)

    def test_r73_returned_in_several_parts(self):
        """R73: each return event is charged for its own items and moment:
        1 GEN at 03-03 19:00 (in the grace), 1 at 03-05 10:00 (40 h, 2
        periods)."""
        order, rental = self._rental_ra()
        self.assertFalse(self._return(order, "2027-03-03 19:00", good=1))
        charge = self._return(order, "2027-03-05 10:00", good=1)
        self.assertEqual(charge.quantity, 1)
        self.assertEqual(charge.late_periods, 2)
        self.assertEqual(charge.amount, 1600.0)
        self.assertEqual(rental.return_status, "returned")
        self.assertEqual(len(self._late_charges(rental)), 1)

    def test_t10_shown_before_charging(self):
        """T10 (R76): at 03-05 08:00, RA (2 out) shows 3,200.00 (38 h, 2
        periods) and no charge exists. The wizard opened at the moment 03-04
        10:00 with 2 good items shows 1,600.00. Cancelling it creates
        nothing."""
        order, rental = self._rental_ra()
        self.assertEqual(self._estimate(rental, "2027-03-05 08:00"), 3200.0)
        self.assertFalse(rental.charge_ids)
        with freeze_time(local("2027-03-05 08:00")):
            action = order.action_rental_return()
            wizard = (
                self.env["rental.return.wizard"]
                .with_context(**action["context"])
                .create({"moment": local("2027-03-04 10:00")})
            )
            wizard.line_ids.qty_good = 2
            self.assertEqual(wizard.line_ids.late_fee_estimate, 1600.0)
            # the estimate follows the moment
            wizard.moment = local("2027-03-05 08:00")
            self.assertEqual(wizard.line_ids.late_fee_estimate, 3200.0)
        wizard.unlink()
        self.assertFalse(
            self.env["rental.charge"].search([("rental_id", "=", rental.id)])
        )
        self.assertEqual(rental.qty_pending, 2)

    def test_r76_estimate_only_for_items_being_returned(self):
        """R76: the wizard's estimate is for the quantities on the line; the
        rental's estimate is for every pending item."""
        order, rental = self._rental_ra()
        self._return(order, "2027-03-03 17:00", good=1)
        self.assertEqual(self._estimate(rental, "2027-03-04 10:00"), 800.0)
        wizard = self._return_wizard(order, "2027-03-04 10:00")
        self.assertEqual(wizard.line_ids.late_fee_estimate, 0.0)
        wizard.line_ids.qty_good = 1
        self.assertEqual(wizard.line_ids.late_fee_estimate, 800.0)
