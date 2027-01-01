# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from .test_hr_employee_calendar_planning import TestHrEmployeeCalendarPlanningCommon


class TestFlexibleRead(TestHrEmployeeCalendarPlanningCommon):
    def test_reading_is_flexible_writes_nothing(self):
        """Reading whether a version is flexible leaves the version as it was. It
        used to write the version, which Odoo first refuses in the read-only
        transaction of a screen that only reads, such as a time off."""
        version = self.employee.version_id
        self.env.flush_all()
        before = datetime(2026, 1, 1)
        self.env.cr.execute(
            "UPDATE hr_version SET write_date = %s WHERE id = %s",
            (before, version.id),
        )
        self.env.invalidate_all()
        self.assertFalse(version.is_flexible)
        self.assertFalse(version.is_fully_flexible)
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(version.write_date, before)
