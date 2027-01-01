# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date

from odoo.tests import TransactionCase, new_test_user

EMPLOYEE_GROUPS = "hr_timesheet.group_hr_timesheet_user,project.group_project_user"
OFFICER_GROUPS = "hr.group_hr_user," + EMPLOYEE_GROUPS

# A week of the default weekly sheets (Monday to Sunday) and the next one.
WEEK_START = date(2026, 3, 2)
WEEK_END = date(2026, 3, 8)
NEXT_WEEK_START = date(2026, 3, 9)
NEXT_WEEK_END = date(2026, 3, 15)


class ReminderCase(TransactionCase):
    """Fictional people: an HR officer who reviews sheets and three technicians."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Public holidays added by other modules' data would move the deadlines.
        cls.env["resource.calendar.leaves"].sudo().search(
            [("resource_id", "=", False)]
        ).unlink()
        cls.company = cls.env.company
        cls.company.write({"sheet_range": "WEEKLY", "timesheet_week_start": "0"})
        cls.Sheet = cls.env["hr_timesheet.sheet"]
        cls.Activity = cls.env["mail.activity"]
        cls.submission = cls.env.ref(
            "hr_timesheet_sheet_activity.activity_sheet_submission"
        )
        cls.resubmission = cls.env.ref(
            "hr_timesheet_sheet_activity.activity_sheet_resubmission"
        )
        cls.review = cls.env.ref("hr_timesheet_sheet_activity.activity_sheet_review")
        cls.officer = cls._user(
            "revisora.ficticia", "Revisora Ficticia", OFFICER_GROUPS
        )
        cls.officer_employee = cls._employee(cls.officer)
        cls.technicians = cls.env["res.users"]
        cls.technician_employees = cls.env["hr.employee"]
        for number in range(1, 4):
            user = cls._user(
                f"tecnico.ficticio.{number}",
                f"Técnico Ficticio {number}",
                EMPLOYEE_GROUPS,
            )
            cls.technicians |= user
            cls.technician_employees |= cls._employee(user)

    @classmethod
    def _user(cls, login, name, groups, company=None):
        company = company or cls.company
        return new_test_user(
            cls.env,
            login=login,
            name=name,
            email=f"{login}@example.com",
            groups=groups,
            company_id=company.id,
            company_ids=[(6, 0, company.ids)],
            tz="UTC",
        )

    @classmethod
    def _employee(cls, user, company=None):
        company = company or cls.company
        return cls.env["hr.employee"].create(
            {
                "name": user.name,
                "user_id": user.id,
                "company_id": company.id,
                "tz": "UTC",
            }
        )

    def _sheet(self, employee, start=WEEK_START, end=WEEK_END, today=WEEK_END):
        return (
            self.Sheet.with_user(employee.user_id)
            .with_company(employee.company_id)
            .with_context(hr_timesheet_sheet_activity_today=today)
            .create(
                {
                    "employee_id": employee.id,
                    "company_id": employee.company_id.id,
                    "date_start": start,
                    "date_end": end,
                }
            )
        )

    def _submit(self, sheet, today=WEEK_END):
        sheet.with_user(sheet.user_id).with_company(sheet.company_id).with_context(
            hr_timesheet_sheet_activity_today=today
        ).action_timesheet_confirm()

    def _reminders(self, user, activity_type=None, sheets=None):
        domain = [
            ("res_model", "=", "hr_timesheet.sheet"),
            ("user_id", "=", user.id),
        ]
        if activity_type:
            domain.append(("activity_type_id", "=", activity_type.id))
        if sheets is not None:
            domain.append(("res_id", "in", sheets.ids))
        return self.Activity.search(domain)

    def _notifications(self, user):
        """Messages that told `user` a timesheet reminder was assigned to them."""
        return self.env["mail.message"].search(
            [
                ("model", "=", "hr_timesheet.sheet"),
                ("message_type", "=", "user_notification"),
                ("partner_ids", "in", user.partner_id.ids),
            ]
        )
