# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Reminders capped per person and period (services survey V10, feature T4)."""

from datetime import date

from odoo import SUPERUSER_ID

from .common import (
    EMPLOYEE_GROUPS,
    NEXT_WEEK_END,
    NEXT_WEEK_START,
    OFFICER_GROUPS,
    ReminderCase,
)


class TestReviewReminderCap(ReminderCase):
    def test_one_review_reminder_per_period(self):
        """V10: three sheets of one week submitted, the reviewer has one reminder."""
        sheets = self.Sheet.browse()
        for employee in self.technician_employees:
            sheet = self._sheet(employee)
            self._submit(sheet)
            sheets |= sheet
        reminders = self._reminders(self.officer, self.review)
        self.assertEqual(len(reminders), 1)
        self.assertIn(reminders.res_id, sheets.ids)
        self.assertEqual(reminders.date_deadline, date(2026, 3, 9))

    def test_reviewer_notified_once_per_period(self):
        """V10: the reviewer is told once, not once for each submitted sheet."""
        for employee in self.technician_employees:
            self._submit(self._sheet(employee))
        self.assertEqual(len(self._notifications(self.officer)), 1)

    def test_reminder_follows_the_sheets_still_to_review(self):
        """V10: approving a sheet moves the reminder to a sheet still waiting,
        without a new notification; it is done once every sheet is reviewed."""
        sheets = self.Sheet.browse()
        for employee in self.technician_employees:
            sheet = self._sheet(employee)
            self._submit(sheet)
            sheets |= sheet
        reminder = self._reminders(self.officer, self.review)
        first = self.Sheet.browse(reminder.res_id)
        first.with_user(self.officer).action_timesheet_done()
        reminder = self._reminders(self.officer, self.review)
        self.assertEqual(len(reminder), 1)
        self.assertIn(reminder.res_id, (sheets - first).ids)
        second = self.Sheet.browse(reminder.res_id)
        second.with_user(self.officer).action_timesheet_refuse()
        reminder = self._reminders(self.officer, self.review)
        self.assertEqual(len(reminder), 1)
        self.assertEqual(reminder.res_id, (sheets - first - second).id)
        (sheets - first - second).with_user(self.officer).action_timesheet_done()
        self.assertFalse(self._reminders(self.officer, self.review))
        self.assertEqual(len(self._notifications(self.officer)), 1)

    def test_one_review_reminder_for_each_period(self):
        """V10: sheets of two weeks give the reviewer one reminder per week."""
        employee_1, employee_2, employee_3 = self.technician_employees
        self._submit(self._sheet(employee_1))
        self._submit(self._sheet(employee_2))
        self._submit(
            self._sheet(
                employee_3, NEXT_WEEK_START, NEXT_WEEK_END, today=NEXT_WEEK_END
            ),
            today=NEXT_WEEK_END,
        )
        reminders = self._reminders(self.officer, self.review)
        self.assertEqual(len(reminders), 2)
        weeks = self.Sheet.browse(reminders.mapped("res_id")).mapped("date_start")
        self.assertEqual(sorted(weeks), [date(2026, 3, 2), NEXT_WEEK_START])

    def test_no_reminder_for_inactive_system_user(self):
        """V10: the system user, which cannot log in, gets no review reminder."""
        self._submit(self._sheet(self.technician_employees[0]))
        root = self.env["res.users"].browse(SUPERUSER_ID)
        self.assertFalse(self._reminders(root))


class TestEmployeeReminderCap(ReminderCase):
    def test_deadline_change_is_not_notified_again(self):
        """V10: editing an overdue sheet moves its deadline, but the employee is
        not sent the reminder again."""
        employee = self.technician_employees[0]
        sheet = self._sheet(employee)
        reminder = self._reminders(employee.user_id, self.submission)
        self.assertEqual(reminder.date_deadline, date(2026, 3, 6))
        sent = len(self._notifications(employee.user_id))
        sheet.with_user(self.officer).with_context(
            hr_timesheet_sheet_activity_today=date(2026, 3, 11)
        ).write({"add_line_project_id": False})
        self.assertEqual(reminder.date_deadline, date(2026, 3, 11))
        self.assertEqual(len(self._notifications(employee.user_id)), sent)


class TestMultiCompanyReminders(ReminderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_2 = cls.env["res.company"].create(
            {"name": "Servicios Ficticios Dos SRL"}
        )
        cls.company_2.write({"sheet_range": "WEEKLY", "timesheet_week_start": "0"})
        # account_payment_base_oca, when installed, refuses a payment provider of a
        # company without a bank journal.
        cls.env["account.journal"].create(
            {
                "name": "Banco Ficticio",
                "type": "bank",
                "code": "BNKF",
                "company_id": cls.company_2.id,
            }
        )
        # One technician works for both companies, with an employee in each.
        cls.technician = cls.technicians[0]
        cls.technician.company_ids = [(4, cls.company_2.id)]
        cls.employee_1 = cls.technician_employees[0]
        cls.employee_2 = cls._employee(cls.technician, cls.company_2)
        cls.officer_2 = cls._user(
            "revisor.otra.empresa",
            "Revisor Otra Empresa",
            OFFICER_GROUPS,
            company=cls.company_2,
        )
        cls._employee(cls.officer_2, cls.company_2)

    def test_one_employee_reminder_per_period(self):
        """V10: two open sheets of one week for the same person (one in each
        company) give that person one reminder to submit."""
        sheet_1 = self._sheet(self.employee_1)
        sheet_2 = self._sheet(self.employee_2)
        reminders = self._reminders(self.technician, sheets=sheet_1 | sheet_2)
        self.assertEqual(len(reminders), 1)
        self.assertEqual(len(self._notifications(self.technician)), 0)

    def test_employee_reminder_moves_to_the_open_sheet(self):
        """V10: submitting the sheet that carries the reminder moves it to the
        other open sheet of the week; submitting that one closes it."""
        sheet_1 = self._sheet(self.employee_1)
        sheet_2 = self._sheet(self.employee_2)
        reminder = self._reminders(self.technician, sheets=sheet_1 | sheet_2)
        carrier = self.Sheet.browse(reminder.res_id)
        other = (sheet_1 | sheet_2) - carrier
        self._submit(carrier)
        reminder = self._reminders(self.technician, sheets=sheet_1 | sheet_2)
        self.assertEqual(len(reminder), 1)
        self.assertEqual(reminder.res_id, other.id)
        self._submit(other)
        self.assertFalse(self._reminders(self.technician, sheets=sheet_1 | sheet_2))

    def test_deleted_sheet_hands_its_reminder_over(self):
        """V10: deleting the open sheet that carries the reminder moves it to the
        other open sheet of the week."""
        sheet_1 = self._sheet(self.employee_1)
        sheet_2 = self._sheet(self.employee_2)
        reminder = self._reminders(self.technician, sheets=sheet_1 | sheet_2)
        carrier = self.Sheet.browse(reminder.res_id)
        other = (sheet_1 | sheet_2) - carrier
        carrier.unlink()
        reminder = self._reminders(self.technician, sheets=other)
        self.assertEqual(len(reminder), 1)

    def test_reviewer_of_another_company_gets_no_reminder(self):
        """V10: an HR officer who cannot open the sheet's company is not reminded
        to review it."""
        self._submit(self._sheet(self.employee_1))
        self.assertTrue(self._reminders(self.officer, self.review))
        self.assertFalse(self._reminders(self.officer_2, self.review))


class TestReviewDeadline(ReminderCase):
    def test_monthly_sheet_review_deadline_skips_the_weekend(self):
        """V10 port: a monthly sheet ending on a Friday is to be reviewed on the
        next Monday, the reviewer's first workday (the 18.0 code looked one day
        ahead for monthly sheets and gave the Saturday)."""
        self.company.sheet_range = "MONTHLY"
        employee = self.technician_employees[0]
        sheet = self._sheet(
            employee, date(2026, 7, 1), date(2026, 7, 31), today=date(2026, 7, 31)
        )
        self._submit(sheet, today=date(2026, 7, 31))
        reminder = self._reminders(self.officer, self.review)
        self.assertEqual(reminder.date_deadline, date(2026, 8, 3))


class TestEmployeeGroupsOnly(ReminderCase):
    def test_employee_without_review_rights_submits(self):
        """V10: an employee with only timesheet rights submits a sheet; the
        reminders are handled for them although they cannot see the reviewer's."""
        user = self._user(
            "tecnica.sin.revision", "Técnica Sin Revisión", EMPLOYEE_GROUPS
        )
        employee = self._employee(user)
        sheet = self._sheet(employee)
        self.assertEqual(len(self._reminders(user, self.submission)), 1)
        self._submit(sheet)
        self.assertFalse(self._reminders(user))
        self.assertEqual(len(self._reminders(self.officer, self.review)), 1)
