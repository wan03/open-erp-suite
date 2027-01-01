# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Public holidays (R5): a list by year, and the button "Load holidays" that adds
a year's holidays to schedules as company-wide time off."""

from datetime import datetime, time

from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class PayrollHoliday(models.Model):
    _name = "l10n_do.payroll.holiday"
    _description = "Public holiday"
    _order = "date, id"

    date = fields.Date(required=True)
    name = fields.Char(required=True)
    year = fields.Integer(compute="_compute_year", store=True, index=True)
    source = fields.Char(required=True, help="The publication that lists this holiday.")

    _date_unique = models.Constraint(
        "unique (date)", "There is already a holiday on this date."
    )

    @api.depends("date")
    def _compute_year(self):
        for holiday in self:
            holiday.year = holiday.date.year if holiday.date else 0


class PayrollHolidayLoad(models.TransientModel):  # pylint: disable=no-wizard-in-models
    _name = "l10n_do.payroll.holiday.load"
    _description = "Load public holidays"

    year = fields.Integer(
        required=True, default=lambda self: fields.Date.context_today(self).year
    )
    calendar_ids = fields.Many2many(
        "resource.calendar",
        string="Working schedules",
        default=lambda self: self.env["resource.calendar"].search(
            [("company_id", "in", [self.env.company.id, False])]
        ),
    )
    holiday_ids = fields.Many2many(
        "l10n_do.payroll.holiday", compute="_compute_holiday_ids", string="Holidays"
    )

    @api.depends("year")
    def _compute_holiday_ids(self):
        for wizard in self:
            wizard.holiday_ids = self.env["l10n_do.payroll.holiday"].search(
                [("year", "=", wizard.year)]
            )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self.env.user.has_group(
            "payroll.group_payroll_manager"
        ):
            raise AccessError(
                self.env._("Only payroll managers can load public holidays.")
            )
        return super().create(vals_list)

    @staticmethod
    def _utc(moment, tz):
        """A naive local moment of ``tz`` as a naive UTC datetime."""
        return tz.localize(moment).astimezone(utc).replace(tzinfo=None)

    def action_load(self):
        self.ensure_one()
        if not self.holiday_ids:
            raise UserError(
                self.env._(
                    "There are no public holidays for %(year)s. Add them to the "
                    "list of holidays first, with their source.",
                    year=self.year,
                )
            )
        if not self.calendar_ids:
            raise UserError(self.env._("Choose the working schedules."))
        Leave = self.env["resource.calendar.leaves"]
        # hr_holidays reads the dates of a company-wide time off as typed by the
        # user in their own time zone and moves them to the schedule's: give them
        # so, so that each holiday covers the whole day in the schedule's zone.
        user_tz = timezone(self.env.user.tz) if self.env.user.tz else utc
        for calendar in self.calendar_ids:
            calendar_tz = timezone(calendar.tz or "UTC")
            for holiday in self.holiday_ids:
                start, stop = (
                    datetime.combine(holiday.date, moment)
                    for moment in (time.min, time.max.replace(microsecond=0))
                )
                if Leave.sudo().search_count(
                    [
                        ("calendar_id", "=", calendar.id),
                        ("resource_id", "=", False),
                        ("date_from", "<=", self._utc(stop, calendar_tz)),
                        ("date_to", ">=", self._utc(start, calendar_tz)),
                    ]
                ):
                    continue
                Leave.sudo().create(
                    {
                        "name": holiday.name,
                        "calendar_id": calendar.id,
                        "company_id": (calendar.company_id or self.env.company).id,
                        "resource_id": False,
                        "date_from": self._utc(start, user_tz),
                        "date_to": self._utc(stop, user_tz),
                    }
                )
        return {"type": "ir.actions.act_window_close"}
