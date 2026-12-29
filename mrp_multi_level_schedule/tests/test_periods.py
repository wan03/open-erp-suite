# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from freezegun import freeze_time

from odoo.exceptions import ValidationError

from .common import ScheduleCase


class TestPeriods(ScheduleCase):
    def periods(self, area=None):
        return [
            (p["start"], p["end"], p["label"])
            for p in (area or self.area).schedule_get_data()["periods"]
        ]

    def test_01_month_periods(self):
        """Acceptance 1 (R1, R2): month periods from the one holding today."""
        self.assertEqual(
            self.periods(),
            [
                (self.d("2027-03-01"), self.d("2027-03-31"), "Mar 2027"),
                (self.d("2027-04-01"), self.d("2027-04-30"), "Apr 2027"),
                (self.d("2027-05-01"), self.d("2027-05-31"), "May 2027"),
            ],
        )
        data = self.area.schedule_get_data()
        self.assertEqual([p["index"] for p in data["periods"]], [1, 2, 3])

    def test_02_week_periods(self):
        """Acceptance 2 (R2): ISO weeks, Monday to Sunday."""
        self.area.schedule_period = "week"
        self.assertEqual(
            self.periods(),
            [
                (self.d("2027-03-08"), self.d("2027-03-14"), "W10 2027"),
                (self.d("2027-03-15"), self.d("2027-03-21"), "W11 2027"),
                (self.d("2027-03-22"), self.d("2027-03-28"), "W12 2027"),
            ],
        )

    def test_03_quarter_periods(self):
        """Acceptance 3 (R2): calendar quarters."""
        self.area.write({"schedule_period": "quarter", "schedule_period_count": 2})
        self.assertEqual(
            self.periods(),
            [
                (self.d("2027-01-01"), self.d("2027-03-31"), "Q1 2027"),
                (self.d("2027-04-01"), self.d("2027-06-30"), "Q2 2027"),
            ],
        )

    def test_04_today_in_warehouse_time_zone(self):
        """Acceptance 4 (R2): today is the warehouse calendar's day."""
        calendar = self.env["resource.calendar"].create(
            {"name": "Fictional hours", "tz": "America/Santo_Domingo"}
        )
        self.wh.calendar_id = calendar
        self.area.schedule_period_count = 1
        with freeze_time("2027-04-01 02:00:00"):
            self.assertEqual(
                self.periods(),
                [(self.d("2027-03-01"), self.d("2027-03-31"), "Mar 2027")],
            )
        with freeze_time("2027-04-01 05:00:00"):
            self.assertEqual(
                self.periods(),
                [(self.d("2027-04-01"), self.d("2027-04-30"), "Apr 2027")],
            )

    def test_05_count_bounds(self):
        """Acceptance 5 (R1): the count is between 1 and 104."""
        for bad in (0, 105):
            with self.assertRaises(ValidationError):
                self.area.schedule_period_count = bad
                self.area.flush_recordset()
        for good in (1, 104):
            self.area.schedule_period_count = good
            self.area.flush_recordset()
            self.assertEqual(len(self.area.schedule_get_data()["periods"]), good)

    def test_06_regrouping_changes_no_data(self):
        """Acceptance 6 (R3): switching the period kind keeps the estimates."""
        self.put_on_schedule(self.pma_top)
        estimate = self.make_estimate(
            self.top, self.stock, "2027-04-01", "2027-04-30", 300
        )
        before = estimate.read(["product_uom_qty", "date_from", "date_to"])
        self.area.schedule_period = "week"
        self.area.schedule_get_data()
        self.area.schedule_period = "month"
        data = self.area.schedule_get_data()
        self.assertEqual(
            estimate.read(["product_uom_qty", "date_from", "date_to"]), before
        )
        self.assertEqual(self.estimates_of(self.top), estimate)
        self.assertEqual(self.row(data, self.top)["lines"]["forecast"][1], 300)
