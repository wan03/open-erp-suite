# Copyright 2020 Brainbean Apps (https://brainbeanapps.com)
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import datetime, time

from dateutil.relativedelta import relativedelta
from pytz import UTC, timezone

from odoo import fields, models

SUBMISSION = "hr_timesheet_sheet_activity.activity_sheet_submission"
RESUBMISSION = "hr_timesheet_sheet_activity.activity_sheet_resubmission"
REVIEW = "hr_timesheet_sheet_activity.activity_sheet_review"

# Reminders are capped per person and period (services survey V10): a person has at
# most one open reminder of each kind for the sheets of one period. The employee's
# reminders (submit, submit again) are one kind, the reviewer's reminder the other.
EMPLOYEE = "employee"
REVIEWER = "reviewer"
REMINDER_TYPES = {
    EMPLOYEE: (SUBMISSION, RESUBMISSION),
    REVIEWER: (REVIEW,),
}


class HrTimesheetSheet(models.Model):
    _inherit = "hr_timesheet.sheet"

    def _get_subscribers(self):
        """Reviewers are going to be notified using activities"""
        res = super()._get_subscribers()
        res = res - self._get_possible_reviewers().mapped("partner_id")
        return res

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("mail_activity_automation_skip"):
            return res

        for sheet in self.filtered(lambda sheet: sheet.state == "draft"):
            # NOTE: user_id is written manually instead of using new_user_id
            # in order to update only activities with different user_id
            activities = sheet.activity_reschedule([RESUBMISSION])
            for activity in activities:
                if activity.user_id == sheet.user_id:
                    continue
                # NOTE: Only assigned user can update the activity
                activity.sudo().write({"user_id": sheet.user_id.id})
            if activities:
                continue

            deadline = sheet._activity_sheet_submission_deadline()

            # NOTE: Instead of updating activities using activity_reschedule,
            # manually update only needed fields
            activities = sheet.activity_reschedule([SUBMISSION])
            for activity in activities:
                values = {}
                if activity.user_id != sheet.user_id:
                    # A new assignee is notified by mail.activity's write
                    values["user_id"] = sheet.user_id.id
                if activity.date_deadline != deadline:
                    # A new deadline alone is not notified again: the reminder
                    # was sent once for this sheet.
                    values["date_deadline"] = deadline
                if values:
                    activity.sudo().write(values)
            if activities:
                continue

            sheet._activity_schedule_capped(
                SUBMISSION, EMPLOYEE, sheet.user_id, deadline
            )

        return res

    def unlink(self):
        drafts = self.filtered(lambda sheet: sheet.state == "draft")
        # A reminder carried by a deleted sheet moves to another sheet of the
        # period that still needs it.
        drafts._activity_release(EMPLOYEE, excluded=self)
        return super().unlink()

    def action_timesheet_draft(self):
        for sheet in self:
            sheet._activity_schedule_capped(
                RESUBMISSION,
                EMPLOYEE,
                sheet.user_id,
                sheet._activity_sheet_resubmission_deadline(),
            )

        return super().action_timesheet_draft()

    def action_timesheet_confirm(self):
        res = super().action_timesheet_confirm()

        self._activity_release(EMPLOYEE)

        for sheet in self:
            for reviewer in sheet._activity_reviewers():
                sheet._activity_schedule_capped(
                    REVIEW,
                    REVIEWER,
                    reviewer,
                    sheet._activity_sheet_review_deadline(reviewer),
                )

        return res

    def action_timesheet_done(self):
        res = super().action_timesheet_done()
        self._activity_release(REVIEWER)
        return res

    def action_timesheet_refuse(self):
        for sheet in self:
            sheet._activity_schedule_capped(
                RESUBMISSION,
                EMPLOYEE,
                sheet.user_id,
                sheet._activity_sheet_resubmission_deadline(),
            )

        res = super().action_timesheet_refuse()
        self._activity_release(REVIEWER)
        return res

    # Reminders capped per person and period -----------------------------------

    def _activity_reviewers(self):
        """Users who get a review reminder for this sheet: the possible reviewers
        that are active internal users allowed in the sheet's company."""
        self.ensure_one()
        company_id = self.company_id.id
        # The employee who submits may not read the reviewers' companies.
        reviewers = (
            self._get_possible_reviewers()
            .sudo()
            .filtered(
                lambda user: user.active
                and user._is_internal()
                and company_id in user.company_ids.ids
            )
        )
        return reviewers.with_env(self.env)

    def _activity_period_sheets(self):
        """Every sheet of this sheet's period, whoever may read it."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("date_start", "=", self.date_start),
                    ("date_end", "=", self.date_end),
                ]
            )
            .sorted("id")
        )

    def _activity_pending_sheets(self, kind, user):
        """Sheets of this sheet's period that still need a reminder of `kind` for
        `user`: open sheets for their employee, submitted sheets for reviewers."""
        self.ensure_one()
        sheets = self._activity_period_sheets()
        if kind == EMPLOYEE:
            return sheets.filtered(
                lambda sheet: sheet.state == "draft" and sheet.user_id == user
            )
        return sheets.filtered(
            lambda sheet: sheet.state == "confirm"
            and user in sheet._activity_reviewers()
        )

    def _activity_type_ids(self, kind):
        data = self.env["ir.model.data"]
        return [
            data._xmlid_to_res_id(xmlid, raise_if_not_found=False)
            for xmlid in REMINDER_TYPES[kind]
        ]

    def _activity_open_reminders(self, kind, user):
        """The open reminders of `kind` assigned to `user` on the sheets of this
        sheet's period."""
        self.ensure_one()
        return (
            self.env["mail.activity"]
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "in", self._activity_period_sheets().ids),
                    ("activity_type_id", "in", self._activity_type_ids(kind)),
                    ("user_id", "=", user.id),
                ],
                order="id",
            )
        )

    def _activity_schedule_capped(self, act_type_xmlid, kind, user, deadline):
        """Schedule a reminder of `kind` for `user` on this sheet, unless the user
        already has one for a sheet of the same period. That one is kept, with the
        earlier of both deadlines, and is not notified again."""
        self.ensure_one()
        if self.env.context.get("mail_activity_automation_skip"):
            return self.env["mail.activity"]
        reminder = self._activity_open_reminders(kind, user)[:1]
        if not reminder:
            return self.activity_schedule(
                act_type_xmlid, date_deadline=deadline, user_id=user.id
            )
        if deadline and reminder.date_deadline > deadline:
            reminder.write({"date_deadline": deadline})
        return reminder

    def _activity_release(self, kind, excluded=None):
        """Close the reminders of `kind` that these sheets carry, or, when the same
        person still has another sheet of the period that needs one, move the
        reminder to that sheet without notifying again."""
        if self.env.context.get("mail_activity_automation_skip"):
            return
        excluded = excluded or self.browse()
        for sheet in self:
            reminders = (
                self.env["mail.activity"]
                .sudo()
                .search(
                    [
                        ("res_model", "=", self._name),
                        ("res_id", "=", sheet.id),
                        ("activity_type_id", "in", self._activity_type_ids(kind)),
                    ],
                    order="id",
                )
            )
            for reminder in reminders:
                pending = (
                    sheet._activity_pending_sheets(kind, reminder.user_id)
                    - sheet
                    - excluded
                )
                if pending:
                    reminder.write({"res_id": pending[0].id})
                else:
                    reminder.action_feedback()

    # Deadlines -----------------------------------------------------------------

    def _activity_sheet_submission_deadline(self):
        """Hook for extensions"""
        self.ensure_one()

        employee_timezone = timezone(self.employee_id.tz or "UTC")
        employee_today = self.env.context.get(
            "hr_timesheet_sheet_activity_today",
            fields.Datetime.now()
            .replace(tzinfo=UTC)
            .astimezone(employee_timezone)
            .date(),
        )

        # Get last workday of employee or last day of period (in user tz)
        datetime_start = datetime.combine(
            self.date_start,
            time.min,
        ).replace(tzinfo=employee_timezone)
        datetime_end = datetime.combine(
            max(self.date_end, employee_today), time.max
        ).replace(tzinfo=employee_timezone)
        worktimes = self.employee_id._list_work_time_per_day(
            datetime_start,
            datetime_end,
        )[self.employee_id.id]
        worktimes = list(filter(lambda worktime: worktime[1] > 0, worktimes))
        if worktimes:
            return worktimes[-1][0]  # Last workday of period
        return datetime_end.date()

    def _activity_sheet_resubmission_deadline(self):
        """Hook for extensions"""
        self.ensure_one()
        return None

    def _activity_sheet_review_deadline(self, reviewer):
        """Hook for extensions"""
        self.ensure_one()

        employee_timezone = timezone(self.employee_id.tz or "UTC")
        employee_today = self.env.context.get(
            "hr_timesheet_sheet_activity_today",
            fields.Datetime.now()
            .replace(tzinfo=UTC)
            .astimezone(employee_timezone)
            .date(),
        )
        deadline = max(self.date_end + relativedelta(days=1), employee_today)

        reviewer_employee = (
            self.env["hr.employee"]
            .sudo()
            .with_context(
                active_test=False,
            )
            .search(
                [("user_id", "=", reviewer.id)],
                limit=1,
            )
        )
        if not reviewer_employee:
            return deadline

        worktimes = reviewer_employee._list_work_time_per_day(
            datetime.combine(deadline, time.min).replace(tzinfo=employee_timezone),
            datetime.combine(
                deadline + self._activity_sheet_review_max_period(), time.max
            ).replace(tzinfo=employee_timezone),
        )[reviewer_employee.id]
        worktimes = list(filter(lambda worktime: worktime[1] > 0, worktimes))
        if worktimes:
            return worktimes[0][0]  # First workday of period
        return (
            datetime.combine(deadline, time.max)
            .replace(tzinfo=employee_timezone)
            .astimezone(timezone(reviewer_employee.tz or "UTC"))
            .date()
        )

    def _activity_sheet_review_max_period(self):
        """Hook for extensions: how far after the end of the sheet's period the
        review deadline looks for the reviewer's first workday (one sheet range)."""
        self.ensure_one()
        sheet_range = self.company_id.sheet_range or "WEEKLY"
        if sheet_range == "MONTHLY":
            return relativedelta(months=1)
        if sheet_range == "DAILY":
            return relativedelta(days=1)
        return relativedelta(weeks=1)
