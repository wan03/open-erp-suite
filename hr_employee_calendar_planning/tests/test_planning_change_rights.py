# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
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


def planning(employee):
    """The planning lines of an employee, with their values."""
    return [
        (line, line.calendar_id, line.date_start, line.date_end)
        for line in employee.calendar_ids.sorted("id")
    ]


def holidays(calendar):
    """The names of a calendar's public holidays."""
    return set(calendar.global_leave_ids.mapped("name"))


class PlanningChangeCommon(TestHrEmployeeCalendarPlanningCommon):
    """Calendars of the common class: calendar1 has the public holidays "Global
    Leave 1" (30 days ago) and "Global Leave 2" (tomorrow), calendar2 has "Global
    Leave 3" (in three months). The first planning line of an employee ends in 10
    days, the second one starts the day after, so the first line brings holidays 1
    and 2 and the second one holiday 3."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.split = fields.Date.context_today(cls.env["hr.employee"]) + timedelta(
            days=10
        )
        cls.hr_manager = new_test_user(
            cls.env,
            login="planning-hr-manager",
            name="Gerente de Personal Ficticio",
            groups="base.group_user,hr.group_hr_manager",
        )
        cls.hr_officer = new_test_user(
            cls.env,
            login="planning-hr-officer",
            name="Oficial de Personal Ficticio",
            groups="base.group_user,hr.group_hr_user",
        )
        cls.plain_user = new_test_user(
            cls.env,
            login="planning-employee",
            name="Empleado Ficticio Sin Permisos",
            groups="base.group_user",
        )

    def setUp(self):
        super().setUp()
        self.hand_made_before = self.hand_made_records()

    def hand_made_records(self):
        """The working time and public holiday records of the calendars that
        people edit by hand, with their values."""
        calendars = self.env["resource.calendar"].search(
            [("auto_generate", "=", False)]
        )
        return {
            calendar: (
                working_hours(calendar),
                calendar.attendance_ids,
                sorted(
                    (leave.name, leave.date_from, leave.date_to)
                    for leave in calendar.leave_ids
                ),
                calendar.leave_ids,
            )
            for calendar in calendars
        }

    def assertHandMadeCalendarsUnchanged(self):
        self.assertEqual(self.hand_made_records(), self.hand_made_before)

    def employee_with_two_lines(self, first=None, second=None):
        """An employee on `first` (calendar1) until `split` and on `second`
        (calendar2) after it."""
        employee = self.env["hr.employee"].create(
            {
                "name": "Empleada Ficticia con Dos Horarios",
                "calendar_ids": [
                    Command.create(
                        {
                            "calendar_id": (first or self.calendar1).id,
                            "date_end": self.split,
                        }
                    ),
                    Command.create(
                        {
                            "calendar_id": (second or self.calendar2).id,
                            "date_start": self.split + timedelta(days=1),
                        }
                    ),
                ],
            }
        )
        lines = employee.calendar_ids
        return employee, lines.filtered("date_end"), lines.filtered("date_start")

    def employee_with_one_line(self, calendar=None):
        employee = self.env["hr.employee"].create(
            {
                "name": "Empleado Ficticio con Un Horario",
                "calendar_ids": [
                    Command.create({"calendar_id": (calendar or self.calendar1).id})
                ],
            }
        )
        return employee, employee.calendar_ids

    def assertGenerated(self, employee, calendar, holiday_names):
        generated = employee.resource_calendar_id
        self.assertTrue(generated.auto_generate)
        self.assertEqual(employee.resource_id.calendar_id, generated)
        self.assertEqual(working_hours(generated), working_hours(calendar))
        self.assertEqual(holidays(generated), holiday_names)


class TestPlanningChangeAsHrManager(PlanningChangeCommon):
    """#341: an HR manager, who may not write public holidays (Community gives
    that to time off officers and access rights administrators), changes an
    employee's planning when its calendars have public holidays."""

    def test_setup_the_manager_cannot_write_public_holidays(self):
        """The situation of the issue: the HR manager may not delete a public
        holiday, whichever modules are installed."""
        leave = self.global_leave1.with_user(self.hr_manager)
        with self.assertRaises(AccessError):
            leave.check_access("unlink")

    @mute_logger("odoo.models.unlink")
    def test_change_the_calendar_of_a_line(self):
        """Changing the working time of a line gives the employee the working
        time and public holidays of the new calendar."""
        employee, line = self.employee_with_one_line()
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        line.with_user(self.hr_manager).calendar_id = self.calendar2
        self.assertGenerated(employee, self.calendar2, {"Global Leave 3"})
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_change_a_line_on_the_employee_form(self):
        """The same change made through the employee, as the form saves it."""
        employee, line = self.employee_with_one_line()
        employee.with_user(self.hr_manager).write(
            {
                "calendar_ids": [
                    Command.update(line.id, {"calendar_id": self.calendar2.id})
                ]
            }
        )
        self.assertGenerated(employee, self.calendar2, {"Global Leave 3"})
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_change_the_dates_of_a_line(self):
        """Moving the end of the first line before tomorrow's holiday drops
        it."""
        employee, first, __ = self.employee_with_two_lines()
        self.assertGenerated(
            employee,
            self.calendar1,
            {"Global Leave 1", "Global Leave 2", "Global Leave 3"},
        )
        today = fields.Date.context_today(employee)
        first.with_user(self.hr_manager).date_end = today
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 3"}
        )
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_remove_a_line(self):
        """Removing the second line removes its public holiday."""
        employee, __, second = self.employee_with_two_lines()
        second.with_user(self.hr_manager).unlink()
        self.assertEqual(len(employee.calendar_ids), 1)
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_remove_a_line_on_the_employee_form(self):
        employee, __, second = self.employee_with_two_lines()
        employee.with_user(self.hr_manager).write(
            {"calendar_ids": [Command.delete(second.id)]}
        )
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_replace_a_line(self):
        """Replacing the current line by one on another calendar, in one save
        (the form deletes the old line and creates the new one)."""
        employee, first, __ = self.employee_with_two_lines()
        employee.with_user(self.hr_manager).write(
            {
                "calendar_ids": [
                    Command.delete(first.id),
                    Command.create(
                        {"calendar_id": self.calendar2.id, "date_end": self.split}
                    ),
                ]
            }
        )
        self.assertEqual(employee.calendar_ids.calendar_id, self.calendar2)
        self.assertEqual(len(employee.calendar_ids), 2)
        self.assertGenerated(employee, self.calendar2, {"Global Leave 3"})
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_plan_a_period_with_the_wizard(self):
        """The planning wizard cuts and removes lines the same way."""
        employee, __ = self.employee_with_one_line()
        today = fields.Date.context_today(employee)
        wizard = (
            self.env["hr.employee.calendar.wizard"]
            .with_user(self.hr_manager)
            .create(
                {
                    "employee_ids": [Command.set(employee.ids)],
                    "calendar_id": self.calendar2.id,
                    "date_start": today - timedelta(days=60),
                    "date_end": self.split,
                }
            )
        )
        wizard.action_apply()
        self.assertEqual(len(employee.calendar_ids), 3)
        # Holidays 1 and 2 fall in the wizard's period, planned on calendar2;
        # calendar2's holiday 3 falls after it, on calendar1 again.
        self.assertGenerated(employee, self.calendar2, set())
        self.assertHandMadeCalendarsUnchanged()


class TestPlanningChangeHandMadeCalendar(PlanningChangeCommon):
    """#341: the regeneration only ever writes the employee's generated calendar,
    never a calendar that people edit by hand, even though it now runs as
    superuser."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hand_made = cls.env["resource.calendar"].create(
            {
                "name": "Horario Ficticio Hecho a Mano",
                "attendance_ids": [
                    Command.create(
                        {
                            "name": "Mañana",
                            "dayofweek": "5",
                            "hour_from": 9.0,
                            "hour_to": 13.0,
                        }
                    )
                ],
                "global_leave_ids": [
                    Command.create(
                        {
                            "name": "Feriado Ficticio del Horario a Mano",
                            "date_from": "2030-02-27 00:00:00",
                            "date_to": "2030-02-27 23:59:59",
                        }
                    )
                ],
            }
        )

    @mute_logger("odoo.models.unlink")
    def test_employee_on_a_hand_made_calendar(self):
        """An employee whose calendar was set by hand gets a new generated
        calendar; the hand-made one keeps its working time and holidays."""
        employee, line = self.employee_with_one_line()
        employee.version_id.resource_calendar_id = self.hand_made
        self.assertEqual(employee.resource_id.calendar_id, self.hand_made)
        self.hand_made_before = self.hand_made_records()
        line.with_user(self.hr_manager).calendar_id = self.calendar2
        self.assertNotEqual(employee.resource_calendar_id, self.hand_made)
        self.assertGenerated(employee, self.calendar2, {"Global Leave 3"})
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_other_version_on_a_hand_made_calendar(self):
        """The employee form works on a version other than the current one (the
        web client passes it as `version_id` in the context), whose calendar was
        set by hand, while the resource has the generated calendar of the current
        version: the hand-made calendar is not rewritten, and the other version
        gets a generated calendar of its own."""
        employee, line = self.employee_with_one_line()
        generated = employee.resource_calendar_id
        generated_lines = generated.attendance_ids, generated.global_leave_ids
        other_version = employee.create_version(
            {
                "date_version": self.split + timedelta(days=30),
                "resource_calendar_id": self.hand_made.id,
            }
        )
        self.assertNotEqual(employee.version_id, other_version)
        self.assertEqual(other_version.resource_calendar_id, self.hand_made)
        self.assertEqual(employee.resource_id.calendar_id, generated)
        self.hand_made_before = self.hand_made_records()
        line.with_user(self.hr_manager).with_context(
            version_id=other_version.id
        ).calendar_id = self.calendar2
        self.assertHandMadeCalendarsUnchanged()
        new_calendar = other_version.resource_calendar_id
        self.assertNotEqual(new_calendar, self.hand_made)
        self.assertNotEqual(new_calendar, generated)
        self.assertTrue(new_calendar.auto_generate)
        self.assertEqual(working_hours(new_calendar), working_hours(self.calendar2))
        self.assertEqual(holidays(new_calendar), {"Global Leave 3"})
        # The current version and the resource keep their generated calendar.
        self.assertEqual(employee.resource_calendar_id, generated)
        self.assertEqual(employee.resource_id.calendar_id, generated)
        self.assertEqual(
            (generated.attendance_ids, generated.global_leave_ids), generated_lines
        )


class TestPlanningChangeOtherUsers(PlanningChangeCommon):
    """#341: the users who could not change a planning before still cannot."""

    @mute_logger("odoo.models.unlink")
    def test_employee_cannot_change_remove_or_replace(self):
        """An employee without HR rights, on their own planning, gets the access
        error they got before, and the planning and calendar stay as they
        were."""
        employee, first, second = self.employee_with_two_lines()
        employee.user_id = self.plain_user
        planning_before = planning(employee)
        generated = employee.resource_calendar_id
        generated_before = (working_hours(generated), holidays(generated))
        as_user = self.plain_user
        attempts = {
            "change": lambda: setattr(
                second.with_user(as_user), "calendar_id", self.calendar1
            ),
            "remove": lambda: second.with_user(as_user).unlink(),
            "replace": lambda: employee.with_user(as_user).write(
                {
                    "calendar_ids": [
                        Command.delete(first.id),
                        Command.create(
                            {"calendar_id": self.calendar2.id, "date_end": self.split}
                        ),
                    ]
                }
            ),
        }
        for name, attempt in attempts.items():
            with self.subTest(name), self.assertRaises(AccessError) as caught:
                attempt()
            model = "hr.employee" if name == "replace" else "hr.employee.calendar"
            self.assertIn(f"({model})", str(caught.exception))
            self.assertEqual(planning(employee), planning_before)
            self.assertEqual(
                (working_hours(generated), holidays(generated)), generated_before
            )
            self.assertEqual(employee.resource_calendar_id, generated)
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_officer_without_public_holidays(self):
        """An HR officer changes, removes and replaces lines on calendars without
        public holidays, as before."""
        employee, first, second = self.employee_with_two_lines(
            self.calendar_morning, self.calendar_afternoon
        )
        officer = self.hr_officer
        second.with_user(officer).calendar_id = self.calendar_morning
        self.assertGenerated(employee, self.calendar_morning, set())
        employee.with_user(officer).write(
            {
                "calendar_ids": [
                    Command.delete(first.id),
                    Command.create(
                        {
                            "calendar_id": self.calendar_afternoon.id,
                            "date_end": self.split,
                        }
                    ),
                ]
            }
        )
        self.assertGenerated(employee, self.calendar_afternoon, set())
        second.with_user(officer).unlink()
        self.assertEqual(employee.calendar_ids.calendar_id, self.calendar_afternoon)
        self.assertGenerated(employee, self.calendar_afternoon, set())
        self.assertHandMadeCalendarsUnchanged()

    @mute_logger("odoo.models.unlink")
    def test_officer_with_public_holidays(self):
        """An HR officer may change an employee's planning as an HR manager may
        (same access rights on planning lines, employees and calendars), so the
        public holidays no longer stop them either. See the PR: the issue asked
        that officers keep what they get today; this is a question for the
        maintainer (.fleet/questions.md)."""
        employee, first, second = self.employee_with_two_lines()
        officer = self.hr_officer
        second.with_user(officer).calendar_id = self.calendar1
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        second.with_user(officer).unlink()
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        employee.with_user(officer).write(
            {
                "calendar_ids": [
                    Command.delete(first.id),
                    Command.create({"calendar_id": self.calendar2.id}),
                ]
            }
        )
        self.assertGenerated(employee, self.calendar2, {"Global Leave 3"})
        self.assertHandMadeCalendarsUnchanged()


class TestPlanningChangeOtherCompany(PlanningChangeCommon):
    """#341: the regeneration runs as superuser only after checking that the
    user may change the employee: an HR manager of one company cannot change,
    through the planning lines, an employee of a company they have no access
    to."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_company = cls.env["res.company"].create(
            {"name": "Empresa Ficticia Dos SRL"}
        )
        if "account.journal" in cls.env:
            # account_payment_base_oca, when installed, refuses a payment
            # provider of a company without a bank journal.
            cls.env["account.journal"].create(
                {
                    "name": "Banco Ficticio",
                    "type": "bank",
                    "code": "BNKF",
                    "company_id": cls.other_company.id,
                }
            )
        cls.other_calendar, cls.other_calendar_2 = cls.env["resource.calendar"].create(
            [
                {
                    "name": name,
                    "company_id": cls.other_company.id,
                    "global_leave_ids": [
                        Command.create(
                            {
                                "name": "Feriado Ficticio de la Otra Empresa",
                                "company_id": cls.other_company.id,
                                "date_from": date_from,
                                "date_to": date_from.replace(hour=23, minute=59),
                            }
                        )
                    ],
                }
                for name, date_from in (
                    (
                        "Horario Ficticio de la Otra Empresa",
                        fields.Datetime.now() + timedelta(days=5),
                    ),
                    (
                        "Otro Horario Ficticio de la Otra Empresa",
                        fields.Datetime.now() + timedelta(days=6),
                    ),
                )
            ]
        )

    @mute_logger("odoo.models.unlink")
    def test_manager_of_another_company(self):
        employee = (
            self.env["hr.employee"]
            .with_company(self.other_company)
            .create(
                {
                    "name": "Empleado Ficticio de la Otra Empresa",
                    "company_id": self.other_company.id,
                    "calendar_ids": [
                        Command.create({"calendar_id": self.other_calendar.id})
                    ],
                }
            )
        )
        line = employee.calendar_ids
        generated = employee.resource_calendar_id
        generated_lines = generated.attendance_ids
        self.assertNotIn(self.other_company, self.hr_manager.company_ids)
        with self.assertRaises(AccessError):
            line.with_user(self.hr_manager).calendar_id = self.other_calendar_2
        self.assertEqual(line.calendar_id, self.other_calendar)
        self.assertEqual(employee.resource_calendar_id, generated)
        self.assertEqual(generated.attendance_ids, generated_lines)
        with self.assertRaises(AccessError):
            line.with_user(self.hr_manager).unlink()
        self.assertTrue(line.exists())


@tagged("post_install", "-at_install")
class TestPlanningChangeTour(HttpCase, PlanningChangeCommon):
    @mute_logger("odoo.models.unlink")
    def test_remove_a_line_on_screen(self):
        """#341: an HR manager removes a planning line on the employee's form; the
        employee loses that line's public holiday."""
        employee, __, __ = self.employee_with_two_lines()
        self.calendar1.name = "Horario Ficticio de Mañana"
        self.calendar2.name = "Horario Ficticio de Tarde"
        self.assertGenerated(
            employee,
            self.calendar1,
            {"Global Leave 1", "Global Leave 2", "Global Leave 3"},
        )
        self.start_tour(
            f"/odoo/action-hr.open_view_employee_list_my/{employee.id}",
            "hr_employee_calendar_planning_remove_tour",
            login=self.hr_manager.login,
        )
        self.assertEqual(employee.calendar_ids.calendar_id, self.calendar1)
        self.assertGenerated(
            employee, self.calendar1, {"Global Leave 1", "Global Leave 2"}
        )
        self.assertHandMadeCalendarsUnchanged()
