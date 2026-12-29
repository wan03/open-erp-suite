# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError

from .common import ScheduleCase


class TestForecastCells(ScheduleCase):
    def setUp(self):
        super().setUp()
        self.put_on_schedule(self.pma_top, self.pma_leg)

    def forecast(self, product):
        row = self.row(self.area.schedule_get_data(), product)
        return row["lines"]["forecast"], row["cells"]

    def test_13_prorated_and_mixed(self):
        """Acceptance 13 (R9, R10): an estimate across periods is prorated."""
        self.make_estimate(self.top, self.stock, "2027-03-16", "2027-04-14", 300)
        self.make_estimate(self.top, self.stock, "2027-05-01", "2027-05-31", 62)
        values, cells = self.forecast(self.top)
        self.assertEqual(values, [160, 140, 62])
        self.assertEqual([c["forecast_mixed"] for c in cells], [True, True, False])
        self.assertEqual([c["forecast_editable"] for c in cells], [False, False, True])

    def test_14_locations_and_archived(self):
        """Acceptance 14 (R9, R10): sub-locations count, other areas not."""
        self.make_estimate(self.leg, self.shelf, "2027-04-01", "2027-04-30", 90)
        self.make_estimate(self.leg, self.stock2, "2027-04-01", "2027-04-30", 500)
        archived = self.make_estimate(
            self.leg, self.stock, "2027-05-01", "2027-05-31", 31
        )
        archived.active = False
        values, cells = self.forecast(self.leg)
        self.assertEqual(values, [0, 90, 0])
        self.assertTrue(cells[1]["forecast_mixed"])
        self.assertFalse(cells[2]["forecast_mixed"])
        self.assertTrue(cells[2]["forecast_editable"])

    def test_15_set_forecast_lifecycle(self):
        """Acceptance 15 (R11): create, update, delete, then nothing."""
        self.area.schedule_needs_run = False
        pma = self.pma_top.with_user(self.planner)
        pma.schedule_set_forecast(self.d("2027-04-01"), 300)
        estimate = self.estimates_of(self.top)
        self.assertEqual(len(estimate), 1)
        self.assertEqual(estimate.location_id, self.stock)
        self.assertEqual(estimate.date_from, self.d("2027-04-01"))
        self.assertEqual(estimate.date_to, self.d("2027-04-30"))
        self.assertEqual(estimate.product_uom_qty, 300)
        self.assertEqual(estimate.product_uom, self.uom_unit)
        self.assertEqual(estimate.company_id, self.area.company_id)
        self.assertTrue(self.area.schedule_needs_run)
        pma.schedule_set_forecast("2027-04-01", 450)
        self.assertEqual(self.estimates_of(self.top), estimate)
        self.assertEqual(estimate.product_uom_qty, 450)
        pma.schedule_set_forecast(self.d("2027-04-01"), 0)
        self.assertFalse(estimate.exists())
        self.area.schedule_needs_run = False
        pma.schedule_set_forecast(self.d("2027-04-01"), 0)
        self.assertFalse(self.estimates_of(self.top))
        self.assertFalse(self.area.schedule_needs_run)

    def test_16_set_forecast_refusals(self):
        """Acceptance 16 (R11): bad values, bad periods and mixed cells."""
        pma = self.pma_top.with_user(self.planner)
        for bad in (-5, "abc", None):
            with self.assertRaises(UserError):
                pma.schedule_set_forecast(self.d("2027-04-01"), bad)
        with self.assertRaises(UserError):
            pma.schedule_set_forecast(self.d("2027-04-02"), 10)
        with self.assertRaises(UserError):
            pma.schedule_set_forecast(self.d("2027-06-01"), 10)
        estimate = self.make_estimate(
            self.top, self.stock, "2027-03-16", "2027-04-14", 300
        )
        with self.assertRaises(UserError):
            pma.schedule_set_forecast(self.d("2027-03-01"), 10)
        self.assertEqual(estimate.product_uom_qty, 300)
        self.assertEqual(self.estimates_of(self.top), estimate)
        pma.schedule_set_forecast(self.d("2027-05-01"), 12.345)
        may = self.estimates_of(self.top) - estimate
        self.assertEqual(may.product_uom_qty, 12.35)

    def fill(self, pmas, period_from, period_to, basis, quantity=0, percentage=100):
        wizard = (
            self.env["mrp.schedule.forecast.fill"]
            .with_user(self.planner)
            .create(
                {
                    "mrp_area_id": self.area.id,
                    "product_mrp_area_ids": [Command.set(pmas.ids)],
                    "period_from": period_from,
                    "period_to": period_to,
                    "basis": basis,
                    "quantity": quantity,
                    "percentage": percentage,
                }
            )
        )
        action = wizard.action_apply()
        return wizard, action

    def test_17_bulk_fixed(self):
        """Acceptance 17 (R12): fixed basis, mixed cells skipped."""
        mixed = self.make_estimate(
            self.top, self.stock, "2027-03-16", "2027-04-14", 300
        )
        may = self.make_estimate(self.top, self.stock, "2027-05-01", "2027-05-31", 62)
        wizard, action = self.fill(self.pma_top | self.pma_leg, 1, 3, "fixed", 100, 50)
        self.assertEqual(wizard.written_count, 4)
        self.assertEqual(wizard.skipped_count, 2)
        self.assertIn("4", action["params"]["message"])
        self.assertIn("2", action["params"]["message"])
        self.assertEqual(mixed.product_uom_qty, 300)
        self.assertEqual(may.product_uom_qty, 50)
        self.assertEqual(len(self.estimates_of(self.leg)), 3)
        values, _cells = self.forecast(self.leg)
        self.assertEqual(values, [50, 50, 50])

    def test_17b_bulk_defaults_to_all_rows(self):
        """R12: no row selected means every row of the schedule."""
        wizard = (
            self.env["mrp.schedule.forecast.fill"]
            .with_user(self.planner)
            .create({"mrp_area_id": self.area.id, "basis": "fixed", "quantity": 7})
        )
        self.assertEqual(wizard.period_from, 1)
        self.assertEqual(wizard.period_to, 3)
        self.assertEqual(wizard.percentage, 100)
        wizard.action_apply()
        self.assertEqual(wizard.written_count, 6)
        self.assertEqual(self.forecast(self.top)[0], [7, 7, 7])

    def test_18_history_bases(self):
        """Acceptance 18 (R12, R13): last year and recent averages."""
        self.done_move(self.top, self.stock, self.customers, 100, "2026-04-05 12:00:00")
        self.done_move(self.top, self.stock, self.customers, 50, "2026-04-20 12:00:00")
        self.done_move(self.top, self.stock, self.customers, 70, "2026-05-02 12:00:00")
        self.done_move(self.top, self.stock, self.customers, 60, "2027-02-20 12:00:00")
        self.done_move(self.top, self.customers, self.stock, 10, "2026-04-25 12:00:00")
        self.done_move(
            self.top, self.stock2, self.customers, 500, "2026-04-10 12:00:00"
        )
        self.fill(self.pma_top, 2, 2, "last_year", percentage=110)
        self.assertEqual(self.forecast(self.top)[0], [0, 154, 0])
        self.fill(self.pma_top, 3, 3, "last_year")
        self.assertEqual(self.forecast(self.top)[0], [0, 154, 70])
        self.fill(self.pma_top, 2, 3, "avg_30")
        self.assertEqual(self.forecast(self.top)[0], [0, 60, 62])

    def test_19_last_year_window(self):
        """Acceptance 19 (R13): the window is the period shifted one year."""
        self.done_move(self.top, self.stock, self.customers, 10, "2027-01-15 12:00:00")
        self.done_move(self.top, self.stock, self.customers, 20, "2027-02-28 12:00:00")
        self.done_move(self.top, self.stock, self.customers, 40, "2027-03-01 12:00:00")
        with freeze_time("2028-03-10 12:00:00"):
            self.area.write({"schedule_period": "quarter", "schedule_period_count": 1})
            self.fill(self.pma_top, 1, 1, "last_year")
            self.assertEqual(self.forecast(self.top)[0], [70])
        # The quarter estimate would make the February cell mixed.
        self.estimates_of(self.top).unlink()
        with freeze_time("2028-02-15 12:00:00"):
            self.area.write({"schedule_period": "month", "schedule_period_count": 1})
            self.fill(self.pma_top, 1, 1, "last_year")
            self.assertEqual(self.forecast(self.top)[0], [20])
