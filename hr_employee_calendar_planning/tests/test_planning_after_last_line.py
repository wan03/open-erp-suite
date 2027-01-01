# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Working time after the last planning line ends (services survey V9, §8 finding 1).

Community's hr_holidays demo data gives "Sharlene Rhodes" and "Paul Williams"
contracts that end on 1 December of the current year, and each a time off that falls
after that day when the database is created from August to December. The planning line
made from such a contract ended on 1 December, and the employee's generated calendar
had no working time after it, so the time off lasted zero days and its validation
failed ("not supposed to work"): the demo data of hr_holidays was not loaded. These
tests use the same dates.
"""

from datetime import date, datetime, time

import pytz
from dateutil.relativedelta import relativedelta
from freezegun import freeze_time

from odoo import Command

from odoo.addons.base.tests.common import BaseCommon

from ..hooks import post_init_hook


class TestPlanningAfterLastLine(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        attendances = []
        for day in range(5):
            attendances += [
                Command.create(
                    {
                        "name": "Mañana",
                        "dayofweek": str(day),
                        "hour_from": 8,
                        "hour_to": 12,
                        "day_period": "morning",
                    }
                ),
                Command.create(
                    {
                        "name": "Tarde",
                        "dayofweek": str(day),
                        "hour_from": 13,
                        "hour_to": 17,
                        "day_period": "afternoon",
                    }
                ),
            ]
        cls.calendar_40h = cls.env["resource.calendar"].create(
            {
                "name": "Jornada ficticia 40 h",
                "tz": "UTC",
                "attendance_ids": attendances,
            }
        )
        cls.calendar_35h = cls.env["resource.calendar"].create(
            {
                "name": "Jornada ficticia 35 h",
                "tz": "UTC",
                "attendance_ids": [
                    Command.create(
                        {
                            "name": "Mañana",
                            "dayofweek": str(day),
                            "hour_from": 7,
                            "hour_to": 14,
                            "day_period": "morning",
                        }
                    )
                    for day in range(5)
                ],
            }
        )

    def _employee(self, name="Empleada Ficticia"):
        employee = (
            self.env["hr.employee"]
            .with_context(skip_employee_calendars_required=True)
            .create({"name": name, "tz": "UTC"})
        )
        # Start without planning lines (creating an employee may add an open one).
        employee.calendar_ids = [Command.clear()]
        return employee

    def _work_days(self, employee, first_day, last_day):
        """Days with working time and their hours, as hr_holidays counts a time off."""
        return employee._list_work_time_per_day(
            pytz.utc.localize(datetime.combine(first_day, time.min)),
            pytz.utc.localize(datetime.combine(last_day, time.max)),
        )[employee.id]

    def test_last_line_applies_after_its_end(self):
        """V9: the last planning line keeps applying after its end date."""
        employee = self._employee()
        employee.calendar_ids = [
            Command.create(
                {
                    "date_start": date(2026, 10, 1),
                    "date_end": date(2026, 12, 1),
                    "calendar_id": self.calendar_40h.id,
                }
            )
        ]
        # Wednesday 9 to Wednesday 16 December 2026: six working days of 8 hours.
        self.assertEqual(
            self._work_days(employee, date(2026, 12, 9), date(2026, 12, 16)),
            [
                (date(2026, 12, 9), 8.0),
                (date(2026, 12, 10), 8.0),
                (date(2026, 12, 11), 8.0),
                (date(2026, 12, 14), 8.0),
                (date(2026, 12, 15), 8.0),
                (date(2026, 12, 16), 8.0),
            ],
        )

    def test_last_line_calendar_is_used_after_its_end(self):
        """V9: after the last line, its own calendar applies, not an earlier one."""
        employee = self._employee()
        employee.calendar_ids = [
            Command.create(
                {
                    "date_end": date(2026, 6, 30),
                    "calendar_id": self.calendar_40h.id,
                }
            ),
            Command.create(
                {
                    "date_start": date(2026, 7, 1),
                    "date_end": date(2026, 9, 30),
                    "calendar_id": self.calendar_35h.id,
                }
            ),
        ]
        # Monday 5 October 2026, after the second line: 7 hours (07:00-14:00).
        self.assertEqual(
            self._work_days(employee, date(2026, 10, 5), date(2026, 10, 5)),
            [(date(2026, 10, 5), 7.0)],
        )
        # Inside the lines nothing changes: 8 hours in June, 7 hours in July.
        self.assertEqual(
            self._work_days(employee, date(2026, 6, 29), date(2026, 6, 29)),
            [(date(2026, 6, 29), 8.0)],
        )
        self.assertEqual(
            self._work_days(employee, date(2026, 7, 6), date(2026, 7, 6)),
            [(date(2026, 7, 6), 7.0)],
        )

    def test_ended_contract_on_several_creation_dates(self):
        """V9: the demo employees' dates, on several database creation dates.

        The planning line is made by the install hook from a version whose contract
        starts on the first day of the month two months back and ends on 1 December,
        as in Community's demo data. Its two time offs after that contract end are
        "Sharlene Rhodes'" (the 9th to the 16th of the current month, after the end
        when the database is made in December) and "Paul Williams'" (the first
        Wednesday four months ahead, after the end when it is made from August).
        Every such time off has working days, whatever the creation day.
        """
        for today in (
            "2026-01-15",
            "2026-06-15",
            "2026-07-31",
            "2026-08-15",
            "2026-09-01",
            "2026-10-31",
            "2026-11-30",
            "2026-12-01",
            "2026-12-15",
            "2026-12-31",
        ):
            with self.subTest(today=today), freeze_time(today):
                current = date.fromisoformat(today)
                start = (current - relativedelta(months=2)).replace(day=1)
                employee = self._employee(f"Empleada Ficticia {today}")
                employee.version_id.write(
                    {
                        "date_version": start,
                        "contract_date_start": start,
                        "contract_date_end": date(current.year, 12, 1),
                        "resource_calendar_id": self.calendar_40h.id,
                    }
                )
                post_init_hook(self.env, employee)
                self.assertEqual(
                    employee.calendar_ids.date_end, date(current.year, 12, 1)
                )
                wednesday = current + relativedelta(months=4, day=1, weekday=2)
                for first_day, last_day in (
                    (current.replace(day=9), current.replace(day=16)),
                    (wednesday, wednesday),
                ):
                    days = self._work_days(employee, first_day, last_day)
                    self.assertTrue(days, f"no working day from {first_day}")
                    self.assertTrue(all(hours == 8.0 for _day, hours in days))
