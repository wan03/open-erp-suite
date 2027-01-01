# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

from .test_hr_employee_calendar_planning import TestHrEmployeeCalendarPlanningCommon


def working_hours(calendar):
    """The working time of a calendar, without its section lines."""
    return sorted(
        (line.week_type or "", line.dayofweek, line.hour_from, line.hour_to)
        for line in calendar.attendance_ids
        if line.display_type != "line_section"
    )


class EmployeeCopyCommon(TestHrEmployeeCalendarPlanningCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hr_manager = new_test_user(
            cls.env,
            login="copy-hr-manager",
            name="Gerente de Personal Ficticio",
            groups="base.group_user,hr.group_hr_manager",
        )
        # Copying reads every copied field, as in Community. With other modules
        # installed some are for other roles only: attendance_manager_id
        # (hr_attendance), l10n_do_tss_payroll_id (l10n_do_payroll_tss).
        for role in (
            "hr_attendance.group_hr_attendance_officer",
            "payroll.group_payroll_user",
        ):
            group = cls.env.ref(role, raise_if_not_found=False)
            if group:
                cls.hr_manager.group_ids += group
        cls.first = cls.env["hr.employee"].create(
            {
                "name": "Empleada Ficticia Original",
                "calendar_ids": [(0, 0, {"calendar_id": cls.calendar1.id})],
            }
        )

    def assertCopyIsIndependent(self, first, second, first_lines, planned=None):
        """The copy has a version and a generated calendar of its own, and the
        first employee's calendar is the one it had, line by line."""
        planned = planned or self.calendar1
        self.assertNotEqual(second, first)
        self.assertEqual(second.version_ids.employee_id, second)
        self.assertEqual(len(first.version_ids), 1)
        self.assertEqual(first.version_ids.employee_id, first)
        self.assertEqual(second.calendar_ids.calendar_id, planned)
        self.assertNotEqual(second.resource_calendar_id, first.resource_calendar_id)
        self.assertTrue(second.resource_calendar_id.auto_generate)
        self.assertEqual(second.resource_id.calendar_id, second.resource_calendar_id)
        self.assertEqual(
            working_hours(second.resource_calendar_id), working_hours(planned)
        )
        self.assertEqual(self.lines(first), first_lines)

    def lines(self, employee):
        """The working time and public holiday records of an employee's
        calendar."""
        calendar = employee.resource_calendar_id
        return calendar.attendance_ids, calendar.global_leave_ids


class TestEmployeeCopy(EmployeeCopyCommon):
    @mute_logger("odoo.models.unlink")
    def test_copy_as_hr_manager(self):
        """#339: an HR manager duplicates an employee who has a planned calendar.
        The copy gets its own version and its own calendar, and duplicating it
        does not touch the first employee's calendar."""
        first = self.first.with_user(self.hr_manager)
        first_lines = self.lines(first)
        self.assertTrue(first.resource_calendar_id.auto_generate)
        second = first.copy()
        self.assertCopyIsIndependent(first, second, first_lines)

    @mute_logger("odoo.models.unlink")
    def test_changing_the_copy_leaves_the_first_alone(self):
        """#339: planning another calendar on the copy changes the copy's working
        time only."""
        first_lines = self.lines(self.first)
        second = self.first.copy()
        second.calendar_ids.calendar_id = self.calendar2
        self.assertEqual(
            working_hours(second.resource_calendar_id), working_hours(self.calendar2)
        )
        self.assertEqual(self.lines(self.first), first_lines)
        self.assertEqual(
            working_hours(self.first.resource_calendar_id),
            working_hours(self.calendar1),
        )

    @mute_logger("odoo.models.unlink")
    def test_copy_when_creation_does_not_generate(self):
        """#339: when creating an employee does not generate its calendar (while
        another module's tests run), the copy still gets a generated calendar of
        its own."""
        first_lines = self.lines(self.first)
        with patch.object(
            type(self.env["hr.employee"]),
            "_test_module_hr_attendance_employee_calendar_planning",
            return_value=False,
        ):
            second = self.first.copy()
        self.assertCopyIsIndependent(self.first, second, first_lines)


@tagged("post_install", "-at_install")
class TestEmployeeCopyTour(HttpCase, EmployeeCopyCommon):
    @mute_logger("odoo.models.unlink")
    def test_duplicate_and_change_the_copy_on_screen(self):
        """#339: the web client's duplicate call (the one its Duplicate action
        makes) gives a copy with its own calendar; changing the copy's planning on
        its form leaves the first employee's calendar alone. #341: both calendars
        have public holidays, which an HR manager may not write."""
        first = self.env["hr.employee"].create(
            {
                "name": "Empleado Ficticio de Mañana",
                "calendar_ids": [(0, 0, {"calendar_id": self.calendar1.id})],
            }
        )
        self.calendar2.name = "Horario Ficticio de Tarde"
        self.assertTrue(self.calendar1.global_leave_ids)
        self.assertTrue(self.calendar2.global_leave_ids)
        self.assertEqual(
            set(first.resource_calendar_id.global_leave_ids.mapped("name")),
            {"Global Leave 1", "Global Leave 2"},
        )
        first_lines = self.lines(first)
        self.authenticate(self.hr_manager.login, self.hr_manager.login)
        second_ids = self.make_jsonrpc_request(
            "/web/dataset/call_kw/hr.employee/copy",
            {
                "model": "hr.employee",
                "method": "copy",
                "args": [[first.id]],
                "kwargs": {
                    "context": {
                        "lang": "en_US",
                        "tz": "UTC",
                        "uid": self.hr_manager.id,
                        "allowed_company_ids": [self.env.company.id],
                    }
                },
            },
        )
        second = self.env["hr.employee"].browse(second_ids)
        self.assertEqual(len(second), 1)
        self.assertCopyIsIndependent(first, second, first_lines)
        self.start_tour(
            f"/odoo/action-hr.open_view_employee_list_my/{second.id}",
            "hr_employee_calendar_planning_copy_tour",
            login=self.hr_manager.login,
        )
        self.assertEqual(second.calendar_ids.calendar_id, self.calendar2)
        self.assertEqual(
            working_hours(second.resource_calendar_id),
            working_hours(self.calendar2),
        )
        self.assertEqual(
            set(second.resource_calendar_id.global_leave_ids.mapped("name")),
            {"Global Leave 3"},
        )
        self.assertEqual(self.lines(first), first_lines)
        self.assertEqual(
            working_hours(first.resource_calendar_id),
            working_hours(self.calendar1),
        )
