# Copyright 2019 Tecnativa - Pedro M. Baeza
# Copyright 2022-2023 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import api, fields, models, modules
from odoo.exceptions import UserError
from odoo.fields import Command, Domain

SECTION_LINES = [
    Command.create(
        {
            "name": "Even week",
            "dayofweek": "0",
            "sequence": "0",
            "hour_from": 0,
            "day_period": "morning",
            "week_type": "0",
            "hour_to": 0,
            "display_type": "line_section",
        }
    ),
    Command.create(
        {
            "name": "Odd week",
            "dayofweek": "0",
            "sequence": "25",
            "hour_from": 0,
            "day_period": "morning",
            "week_type": "1",
            "hour_to": 0,
            "display_type": "line_section",
        }
    ),
]


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    calendar_ids = fields.One2many(
        comodel_name="hr.employee.calendar",
        inverse_name="employee_id",
        string="Calendar planning",
        copy=True,
        groups="hr.group_hr_user",
    )

    def _get_planning_calendars(self, from_date, to_date):
        self.ensure_one()
        # We need to use sudo to avoid the error  odoo.exceptions.AccessError:
        # The fields “calendar_ids”, which you are trying to read, are not
        # available for employee public profiles.
        return self.sudo().calendar_ids.filtered(
            lambda x: (not x.date_start or (from_date and x.date_start <= from_date))
            and (not x.date_end or (to_date and x.date_end >= to_date))
        )

    @api.model
    def default_get(self, fields):
        """Set calendar_ids default value to cover all use cases."""
        vals = super().default_get(fields)
        if not self._test_module_hr_attendance_employee_calendar_planning():
            return vals
        if "calendar_ids" in fields and not vals.get("calendar_ids"):
            vals["calendar_ids"] = [
                Command.create(
                    {"calendar_id": self.env.company.resource_calendar_id.id}
                ),
            ]
        return vals

    def _regenerate_calendar(self):
        self.ensure_one()
        if not self.version_id:
            # It is important that if there is no auto-generated version_id (from the
            # create method of hr.employee.calendar), we do not regenerate the calendar
            # "yet"; this will be done later in the create method of hr.employee.
            return
        vals_list = []
        today = fields.Date.context_today(self)
        active_planning = self._get_planning_calendars(today, today)
        if active_planning:
            planning_to_use = active_planning[:1]
        elif self.calendar_ids:
            sorted_calendars = self.calendar_ids.sorted(
                key=lambda r: r.date_end or r.date_start, reverse=True
            )
            planning_to_use = sorted_calendars[:1]
        else:
            return
        current_calendar = planning_to_use.calendar_id
        two_weeks = bool(current_calendar.two_weeks_calendar)
        # Only the calendar generated for the employee is rewritten, never one that
        # people edit by hand, even when the version is not the current one and the
        # resource has the generated calendar of the current version
        # (open-erp-suite #341: this may run as superuser).
        generated = self._get_generated_calendar()
        if generated:
            generated.attendance_ids.unlink()
            generated.two_weeks_calendar = two_weeks
        seq = 0
        for week in ["0", "1"] if two_weeks else ["0"]:
            if two_weeks:
                section_vals = SECTION_LINES[int(week)]
                section_vals[2]["sequence"] = seq
                vals_list.append(section_vals)
                seq += 1
            if two_weeks:
                attendances = current_calendar.attendance_ids.filtered(
                    lambda x, w=week: x.week_type == w
                )
            else:
                attendances = current_calendar.attendance_ids
            for attendance_line in attendances:
                if attendance_line.display_type == "line_section":
                    continue
                data = attendance_line.copy_data(
                    {
                        "calendar_id": self.resource_calendar_id.id,
                        "week_type": week if two_weeks else False,
                        "sequence": seq,
                    }
                )[0]
                seq += 1
                vals_list.append((0, 0, data))
        if not generated:
            generated = self.env["resource.calendar"].create(
                {
                    "active": False,
                    "company_id": self.company_id.id,
                    "auto_generate": True,
                    "name": self.env._("Auto generated calendar for employee")
                    + f" {self.name}",
                    "attendance_ids": vals_list,
                    "two_weeks_calendar": two_weeks,
                    "tz": self.tz,
                }
            )
            # We define only self.version_id.resource_calendar_id because the
            # _inverse_resource_calendar_id() method in hr.version defines
            # employee.resource_id.calendar_id
            # We also don't need to define the employee's self.resource_calendar_id
            # because it is a related version_id.resource_calendar_id
            self.version_id.resource_calendar_id = generated
        else:
            generated.attendance_ids = vals_list
        if planning_to_use:
            generated.hours_per_day = current_calendar.hours_per_day
            self.copy_global_leaves()

    def _get_generated_calendar(self):
        """The calendar generated for this employee from its planning, or no
        calendar when the employee's calendar is one that people edit by hand."""
        self.ensure_one()
        calendar = self.resource_calendar_id
        return calendar if calendar.auto_generate else calendar.browse()

    def copy_global_leaves(self):
        self.ensure_one()
        generated = self._get_generated_calendar()
        if not generated:
            # Never add or remove public holidays of a calendar that people edit by
            # hand (open-erp-suite #341).
            return []
        leave_ids = []
        for calendar in self.calendar_ids:
            global_leaves = calendar.calendar_id.global_leave_ids
            if calendar.date_start:
                global_leaves = global_leaves.filtered(
                    lambda x, c=calendar: x.date_from.date() >= c.date_start
                )
            if calendar.date_end:
                global_leaves = global_leaves.filtered(
                    lambda x, c=calendar: x.date_from.date() <= c.date_end
                )
            leave_ids += global_leaves.ids
        vals = [
            leave.copy_data({"calendar_id": generated.id})[0]
            for leave in self.env["resource.calendar.leaves"].search(
                [("id", "in", leave_ids)], order="date_from asc"
            )
        ]
        existing_leaves_mapping = {e.date_from: e for e in generated.global_leave_ids}
        requested_create_dates = [(e.get("date_from"), e.get("date_to")) for e in vals]
        new_vals = [
            v
            for v in vals
            if not (
                v.get("date_from") in existing_leaves_mapping
                and v.get("date_to")
                == existing_leaves_mapping[v.get("date_from")].date_to
            )
        ]
        to_unlink = generated.global_leave_ids.filtered(
            lambda x: (x.date_from, x.date_to) not in requested_create_dates
        )
        to_unlink.unlink()
        return self.env["resource.calendar.leaves"].create(new_vals).ids

    def regenerate_calendar(self):
        for item in self:
            item._regenerate_calendar()

    def _regenerate_calendar_after_planning_change(self):
        """Regenerate the calendars of these employees after their planning lines
        were changed or removed (open-erp-suite #341).

        The regeneration creates and deletes public holidays of the generated
        calendar, which Community lets only time off officers and access rights
        administrators do, so an HR manager could not change a planning whose
        calendars have public holidays. It runs as superuser, as the creation of a
        planning line already did, once the user is known to be allowed to change
        these employees; `_regenerate_calendar` only writes the generated calendar.
        """
        self.check_access("write")
        for employee in self.sudo():
            employee._regenerate_calendar()

    def _plan_calendar(self, calendar, date_start, date_end):
        """Plan the working time between both dates, cutting the planning lines
        that overlap them. A line covering the whole period is split, so the
        employee recovers its working time after the period."""
        self.ensure_one()
        vals_list = [
            {
                "employee_id": self.id,
                "date_start": date_start,
                "date_end": date_end,
                "calendar_id": calendar.id,
            }
        ]
        for line in self.calendar_ids:
            if (line.date_end and line.date_end < date_start) or (
                line.date_start and line.date_start > date_end
            ):
                continue
            if not line.date_end or line.date_end > date_end:
                vals_list.append(
                    {
                        "employee_id": self.id,
                        "date_start": date_end + timedelta(days=1),
                        "date_end": line.date_end,
                        "calendar_id": line.calendar_id.id,
                    }
                )
            if not line.date_start or line.date_start < date_start:
                line.date_end = date_start - timedelta(days=1)
            else:
                line.unlink()
        return self.env["hr.employee.calendar"].create(vals_list)

    def copy_data(self, default=None):
        # hr.version's employee_id is copied with the other fields of the version
        # (hr/models/hr_version.py), so the new employee's version is first created
        # for this employee, on the same date as its current version, which breaks
        # the unique index hr_version_check_unique_date_version. Leave it empty:
        # hr.employee._create links the version to the new employee.
        default = dict(default or {})
        default.setdefault("employee_id", False)
        return super().copy_data(default)

    def copy(self, default=None):
        self.ensure_one()
        default = dict(default or {})
        planned_calendar = self.calendar_ids[:1].calendar_id
        if planned_calendar and "resource_calendar_id" not in default:
            # Start the copy on a planned calendar, not on this employee's generated
            # one: regenerating the copy's calendar would rewrite this employee's.
            default["resource_calendar_id"] = planned_calendar.id
        new = super().copy(default)
        if new.calendar_ids and not new.resource_calendar_id.auto_generate:
            new.regenerate_calendar()
        return new

    def _test_module_hr_attendance_employee_calendar_planning(self):
        """This method indicates whether the module currently being executed is the
        one of interest for performing various actions.
        Generally, only the `hr_employee_calendar_planning` module will be checked,
        but if, for example, there is another module that depends on it (such as
        `hr_attendance_employee_calendar_planning`), that other module will need to
        override this method to add the specific condition for that test.
        Example:
        condition = super()._test_module_hr_attendance_employee_calendar_planning()
        condition_extra = not modules.module.current_test or (
            modules.module.current_test
            and modules.module.current_test.test_module
            == "hr_attendance_employee_calendar_planning"
        )
        return condition or condition_extra
        """
        return not modules.module.current_test or (
            modules.module.current_test
            and modules.module.current_test.test_module
            == "hr_employee_calendar_planning"
        )

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        if not self._test_module_hr_attendance_employee_calendar_planning():
            return res
        # Avoid creating an employee without calendars
        if (
            not self.env.context.get("skip_employee_calendars_required")
            and not self.env.context.get("install_mode")
            and res.filtered(lambda x: not x.calendar_ids)
        ):
            raise UserError(
                self.env._("You can not create employees without any calendar.")
            )
        for employee in res.filtered("calendar_ids"):
            employee.sudo().regenerate_calendar()
        return res


class HrEmployeeCalendar(models.Model):
    _name = "hr.employee.calendar"
    _description = "Employee Calendar"
    _order = "date_end desc"

    date_start = fields.Date(string="Start Date")
    date_end = fields.Date(string="End Date")
    employee_id = fields.Many2one(
        comodel_name="hr.employee", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="employee_id.company_id")
    calendar_id = fields.Many2one(
        comodel_name="resource.calendar",
        string="Working Time",
        required=True,
        check_company=True,
        ondelete="restrict",
    )

    _date_consistency = models.Constraint(
        "CHECK(date_start <= date_end)",
        "Date end should be higher than date start",
    )

    def _related_action_format_error_message(self):
        return self.env._(
            "The employee %s has already a calendar assigned that overalps this period",
            self.employee_id.name,
        )

    @api.constrains("date_start", "date_end", "employee_id")
    def _check_overlap(self):
        for record in self:
            domain = Domain(
                [
                    ("employee_id", "=", record.employee_id.id),
                    ("id", "!=", record.id),
                ]
            )
            if record.date_end:
                domain &= Domain(
                    [
                        "|",
                        ("date_start", "<=", record.date_end),
                        ("date_start", "=", False),
                    ]
                )
            if record.date_start:
                domain &= Domain(
                    [
                        "|",
                        ("date_end", ">=", record.date_start),
                        ("date_end", "=", False),
                    ]
                )
            if self.search_count(list(domain)):
                raise UserError(record._related_action_format_error_message())

    @api.model_create_multi
    def create(self, vals):
        calendars = super().create(vals)
        for calendar in calendars:
            calendar.employee_id.sudo()._regenerate_calendar()
        return calendars

    def write(self, vals):
        res = super().write(vals)
        self.employee_id._regenerate_calendar_after_planning_change()
        return res

    def unlink(self):
        employees = self.employee_id
        res = super().unlink()
        employees._regenerate_calendar_after_planning_change()
        return res
