# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #239 part 2.3 (OCA/payroll PR #330): worked time counts only the days on
which the employment version is in effect, in the schedule's time zone."""

from datetime import date

from odoo.tests import tagged

from .common import PayrollFixCase


@tagged("post_install", "-at_install")
class TestVersionWindow(PayrollFixCase):
    def _work(self, version, date_from=date(2026, 6, 1), date_to=date(2026, 6, 30)):
        return self._lines(
            self.env["hr.payslip"].get_worked_day_lines(version, date_from, date_to)
        )

    def test_version_ends_in_period(self):
        """2.3: a version that ends on Wednesday 2026-06-10 gives the 8 working
        days from June 1 to June 10, not the whole month."""
        self.version.contract_date_end = date(2026, 6, 10)
        work = self._work(self.version)["WORK100"]
        self.assertEqual(work["number_of_days"], 8.0)
        self.assertEqual(work["number_of_hours"], 64.0)

    def test_version_starts_in_period(self):
        """2.3: a version that starts on Monday 2026-06-15 gives the 12 working
        days from June 15 to June 30."""
        bruno = self._employee(
            "Bruno Inventado Gómez", "bruno.inventado@example.com", date(2026, 6, 15)
        )
        work = self._work(bruno.version_id)["WORK100"]
        self.assertEqual(work["number_of_days"], 12.0)
        self.assertEqual(work["number_of_hours"], 96.0)

    def test_holiday_after_the_version_is_ignored(self):
        """2.3: a company holiday after the version ended is not a leave of this
        payslip."""
        self.version.contract_date_end = date(2026, 6, 10)
        self._company_holiday(date(2026, 6, 15))
        self.assertEqual(set(self._work(self.version)), {"WORK100"})

    def test_version_outside_period_zero_line(self):
        """2.3: a version not in effect on any day of the period gives an
        explicit WORK100 line of zero days and zero hours, and no leave line."""
        self.version.contract_date_end = date(2026, 5, 31)
        self._company_holiday(date(2026, 6, 4))
        work = self._work(self.version)
        self.assertEqual(set(work), {"WORK100"})
        self.assertEqual(work["WORK100"]["number_of_days"], 0.0)
        self.assertEqual(work["WORK100"]["number_of_hours"], 0.0)
        self.assertEqual(work["WORK100"]["contract_id"], self.version.id)

    def test_version_after_period_zero_line(self):
        """2.3: a version that starts after the period also gives a zero WORK100
        line."""
        later = self._employee(
            "Carla Supuesta Díaz", "carla.supuesta@example.com", date(2026, 7, 1)
        )
        work = self._work(later.version_id)["WORK100"]
        self.assertEqual((work["number_of_days"], work["number_of_hours"]), (0.0, 0.0))

    def test_schedule_time_zone(self):
        """2.3: the period is read in the schedule's time zone. With an evening
        shift (14:00-22:00, Santo Domingo, UTC-4), the last day of June counts in
        full: 22 days and 176 hours, not a shift cut at 20:00 local time (midnight
        UTC)."""
        evening = self._calendar("Turno de tarde", [(14, 22)])
        self.ana.resource_calendar_id = evening
        self.version.resource_calendar_id = evening
        work = self._work(self.version)["WORK100"]
        self.assertEqual(work["number_of_hours"], 176.0)
        self.assertEqual(work["number_of_days"], 22.0)
