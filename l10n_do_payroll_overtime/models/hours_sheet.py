# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Weekly hours sheets (R40-R46 of specs/l10n_do_payroll_statutory_pay.md): the
intervals an employee worked in a week, from closed attendances or typed by the
payroll officer, and their classification."""

from datetime import datetime, time, timedelta

from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.l10n_do_payroll.models.figure import format_day
from odoo.addons.l10n_do_payroll.models.lookup import Collector

from . import hours as engine

STATES = [("borrador", "Draft"), ("aprobada", "Approved"), ("pagada", "Paid")]
KINDS = [
    (engine.WORK, "Working week"),
    (engine.HOLIDAY, "Public holiday"),
    (engine.REST, "Weekly rest"),
]
CODES = [
    (engine.HEX35, "Overtime (35 %)"),
    (engine.HEX100, "Overtime over 68 hours (100 %)"),
    (engine.NOCT, "Night work increase"),
    (engine.NOCT_HEX, "Night increase on overtime"),
    (engine.FERIADO, "Work on a public holiday"),
    (engine.DESCANSO, "Work on the weekly rest"),
]
REST_CHOICES = [("pago", "Pay"), ("descanso_compensatorio", "Compensatory rest")]
# Context key under which the module itself writes on the lines of a sheet
# that is no longer a draft (the payslip that used them).
SYSTEM = "l10n_do_overtime_system"
DEFAULT_TZ = "America/Santo_Domingo"


def week_monday(day):
    return day - timedelta(days=day.weekday())


class HoursSheet(models.Model):
    _name = "l10n_do.payroll.hours.sheet"
    _description = "Weekly hours sheet"
    _inherit = ["mail.thread"]
    _order = "week_start desc, employee_id"
    _check_company_auto = True
    _rec_names_search = ["employee_id.name"]

    name = fields.Char(compute="_compute_name")
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        index=True,
        check_company=True,
        tracking=True,
        domain="[('company_id', '=', company_id)]",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    week_start = fields.Date(
        string="Week of",
        required=True,
        help="The Monday the week starts on; the week ends on Sunday at 24:00.",
    )
    week_end = fields.Date(compute="_compute_week_end", store=True)
    state = fields.Selection(
        STATES, required=True, default="borrador", readonly=True, tracking=True
    )
    approved_by_id = fields.Many2one("res.users", string="Approved by", readonly=True)
    approved_on = fields.Datetime(readonly=True)
    line_ids = fields.One2many(
        "l10n_do.payroll.hours.line", "sheet_id", string="Worked intervals"
    )
    result_ids = fields.One2many(
        "l10n_do.payroll.hours.result", "sheet_id", string="Classified hours"
    )
    worked_hours = fields.Float(readonly=True, digits=(16, 2))
    working_week_hours = fields.Float(readonly=True, digits=(16, 2))
    scheduled_hours = fields.Float(readonly=True, digits=(16, 2))
    overtime_35_hours = fields.Float(
        string="Overtime hours (35 %)", readonly=True, digits=(16, 2)
    )
    overtime_100_hours = fields.Float(
        string="Overtime hours (100 %)", readonly=True, digits=(16, 2)
    )
    night_hours = fields.Float(
        string="Hours with night increase", readonly=True, digits=(16, 2)
    )
    holiday_hours = fields.Float(readonly=True, digits=(16, 2))
    rest_hours = fields.Float(string="Weekly-rest hours", readonly=True, digits=(16, 2))
    pending_decisions = fields.Char(
        readonly=True,
        help="Decisions this week needs that the company has not answered: the "
        "hours shown take no option of them, and the payslip will stop until "
        "they are answered.",
    )
    open_attendance_note = fields.Text(
        string="Attendances without check-out", compute="_compute_notes"
    )
    payslip_ids = fields.Many2many("hr.payslip", compute="_compute_payslip_ids")
    quarter_warning = fields.Text(
        string="Quarterly limit",
        compute="_compute_quarter_warning",
        help="Warning H-W1: more than 80 overtime hours in a calendar quarter, with "
        "this sheet (CT art. 155). It does not block anything.",
    )

    _employee_week_unique = models.Constraint(
        "unique (employee_id, week_start)",
        "An employee has one hours sheet per week.",
    )

    @api.depends("week_start")
    def _compute_week_end(self):
        for sheet in self:
            sheet.week_end = (
                sheet.week_start + timedelta(days=6) if sheet.week_start else False
            )

    @api.depends("employee_id", "week_start")
    @api.depends_context("lang")
    def _compute_name(self):
        for sheet in self:
            if sheet.employee_id and sheet.week_start:
                sheet.name = self.env._(
                    "%(employee)s, week of %(day)s",
                    employee=sheet.employee_id.name,
                    day=format_day(sheet.week_start),
                )
            else:
                sheet.name = False

    @api.depends("line_ids.payslip_id")
    def _compute_payslip_ids(self):
        for sheet in self:
            sheet.payslip_ids = sheet.line_ids.payslip_id

    @api.constrains("week_start")
    def _check_week_start(self):
        for sheet in self:
            if sheet.week_start.weekday() != 0:
                raise ValidationError(self.env._("A week starts on a Monday (R40)."))

    @api.onchange("week_start")
    def _onchange_week_start(self):
        if self.week_start:
            self.week_start = week_monday(self.week_start)

    # Time zone and week ----------------------------------------------------------

    def _l10n_do_tz(self):
        """The company's time zone (R40), or else the employee's schedule's."""
        self.ensure_one()
        name = (
            self.company_id.tz
            or self._l10n_do_calendar().tz
            or self.employee_id.tz
            or DEFAULT_TZ
        )
        return timezone(name)

    def _l10n_do_local(self, moment):
        """A UTC datetime of the database as a naive local one."""
        return utc.localize(moment).astimezone(self._l10n_do_tz()).replace(tzinfo=None)

    def _l10n_do_utc(self, moment):
        """A naive local datetime as a naive UTC one."""
        return self._l10n_do_tz().localize(moment).astimezone(utc).replace(tzinfo=None)

    def _l10n_do_bounds(self):
        """The week in UTC: Monday 00:00 to the next Monday 00:00, local."""
        self.ensure_one()
        start = datetime.combine(self.week_start, time.min)
        return (
            self._l10n_do_utc(start),
            self._l10n_do_utc(start + timedelta(days=7)),
        )

    def _l10n_do_version(self, day=None):
        self.ensure_one()
        return self.employee_id.sudo()._get_version(day or self.week_start)

    def _l10n_do_calendar(self):
        version = self._l10n_do_version() if self.employee_id else False
        return (
            version.resource_calendar_id if version else False
        ) or self.employee_id.resource_calendar_id

    def _l10n_do_schedule(self):
        """Weekday -> (hour_from, hour_to) of the schedule's attendances."""
        calendar = self._l10n_do_calendar()
        schedule = {}
        if not calendar:
            return schedule
        attendances = calendar.attendance_ids.filtered(
            lambda a: a.day_period != "lunch" and not a.display_type
        )
        if calendar.two_weeks_calendar:
            week_type = str(
                self.env["resource.calendar.attendance"].get_week_type(self.week_start)
            )
            attendances = attendances.filtered(lambda a: a.week_type == week_type)
        for attendance in attendances:
            schedule.setdefault(int(attendance.dayofweek), []).append(
                (attendance.hour_from, attendance.hour_to)
            )
        return schedule

    def _l10n_do_holidays(self):
        """The public holidays of the employee's schedule in the week (H3 R5):
        the company-wide time off of the schedule that covers the day's noon."""
        self.ensure_one()
        calendar = self._l10n_do_calendar()
        Leave = self.env["resource.calendar.leaves"].sudo()
        found = set()
        for offset in range(7):
            day = self.week_start + timedelta(days=offset)
            noon = self._l10n_do_utc(datetime.combine(day, time(12)))
            if Leave.search_count(
                [
                    ("resource_id", "=", False),
                    (
                        "calendar_id",
                        "in",
                        [calendar.id, False] if calendar else [False],
                    ),
                    ("company_id", "in", [self.company_id.id, False]),
                    ("date_from", "<=", noon),
                    ("date_to", ">=", noon),
                ]
            ):
                found.add(day)
        return found

    def _l10n_do_week(self):
        """The engine's view of this week."""
        self.ensure_one()
        intervals = [
            (
                line.id,
                self._l10n_do_local(line.start),
                self._l10n_do_local(line.end),
            )
            for line in self.line_ids
        ]
        return engine.Week(
            self.week_start,
            intervals,
            self._l10n_do_schedule(),
            self._l10n_do_holidays(),
        )

    def _l10n_do_options(self, week, day, collector):
        """The options of D14 and D15 in force on ``day``, asked only when the
        week needs them (R42, R44)."""
        Decision = self.env["l10n_do.payroll.decision"]
        d14 = d15 = None
        if week.needs_d14:
            d14 = Decision.l10n_do_get_decision("D14", day, self.company_id, collector)
        if week.needs_d15:
            d15 = Decision.l10n_do_get_decision("D15", day, self.company_id, collector)
        return d14, d15

    # Notes -------------------------------------------------------------------------

    def _l10n_do_open_attendances(self):
        """The employee's attendances without check-out that start in the week:
        they are not in the sheet (R40)."""
        self.ensure_one()
        if not self.employee_id or not self.week_start:
            return self.env["hr.attendance"]
        start, end = self._l10n_do_bounds()
        return (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("check_out", "=", False),
                    ("check_in", "<", end),
                    ("check_in", ">=", start - timedelta(days=1)),
                ],
                order="check_in",
            )
        )

    @api.depends("employee_id", "week_start", "line_ids")
    @api.depends_context("lang")
    def _compute_notes(self):
        for sheet in self:
            notes = [
                self.env._(
                    "The attendance that starts on %(moment)s has no check-out: "
                    "it is not in the sheet. Record the check-out in Attendances "
                    "and load them again, or type the interval.",
                    moment=sheet._l10n_do_local(attendance.check_in).strftime(
                        "%d/%m/%Y %H:%M"
                    ),
                )
                for attendance in sheet._l10n_do_open_attendances()
            ]
            sheet.open_attendance_note = "\n".join(notes) or False

    # Quarterly limit (R48) ---------------------------------------------------------

    @api.model
    def _l10n_do_quarter_overtime(
        self, employee, company, day_from, day_to, extra=None
    ):
        """The overtime hours (DO_HEX35 and DO_HEX100) of the employee's
        approved or paid sheets, and of the sheets ``extra``, on the days from
        ``day_from`` to ``day_to``."""
        results = (
            self.env["l10n_do.payroll.hours.result"]
            .sudo()
            .search(
                [
                    ("sheet_id.employee_id", "=", employee.id),
                    ("sheet_id.company_id", "=", company.id),
                    ("date", ">=", day_from),
                    ("date", "<=", day_to),
                    ("code", "in", (engine.HEX35, engine.HEX100)),
                    "|",
                    ("sheet_id.state", "in", ("aprobada", "pagada")),
                    ("sheet_id", "in", (extra or self.browse()).ids),
                ]
            )
        )
        return round(sum(results.mapped("hours")), 2)

    @api.model
    def _l10n_do_quarter_message(self, employee, total):
        """H-W1, or None when the total is within the limit (R48)."""
        if total <= engine.QUARTER_LIMIT:
            return None
        return self.env._(
            "%(employee)s has %(hours)s overtime hours in the quarter; the limit "
            "is %(limit)s (CT art. 155).",
            employee=employee.name,
            hours=engine.format_hours(total),
            limit=engine.QUARTER_LIMIT,
        )

    @api.depends("result_ids", "employee_id", "week_start")
    @api.depends_context("lang")
    def _compute_quarter_warning(self):
        """R48: each quarter the week touches, counted up to the week's end."""
        for sheet in self:
            messages = []
            if sheet.employee_id and sheet.week_start and sheet.id:
                quarters = {
                    engine.quarter(sheet.week_start),
                    engine.quarter(sheet.week_end),
                }
                for first, last in sorted(quarters):
                    total = self._l10n_do_quarter_overtime(
                        sheet.employee_id,
                        sheet.company_id,
                        first,
                        min(last, sheet.week_end),
                        extra=sheet,
                    )
                    message = self._l10n_do_quarter_message(sheet.employee_id, total)
                    if message:
                        messages.append(message)
            sheet.quarter_warning = "\n".join(messages) or False

    # Classification (R41-R46) -------------------------------------------------------

    def _l10n_do_refresh(self):
        """Classify the sheet's hours again, with the decisions in force on the
        week's Monday."""
        Result = self.env["l10n_do.payroll.hours.result"].sudo()
        for sheet in self:
            week = sheet._l10n_do_week()
            collector = Collector()
            d14, d15 = sheet._l10n_do_options(week, sheet.week_start, collector)
            rows = week.rows(d14, d15)
            sheet.result_ids.sudo().unlink()
            Result.create(
                [
                    {
                        "sheet_id": sheet.id,
                        "line_id": key,
                        "date": week.date(day),
                        "kind": kind,
                        "code": code,
                        "hours": float(engine.hours(seconds)),
                    }
                    for (day, key, kind, code), seconds in sorted(rows.items())
                ]
            )
            totals = dict.fromkeys(engine.CODES, 0)
            for (_day, _key, _kind, code), seconds in rows.items():
                totals[code] += seconds
            worked = sum(piece.seconds for piece in week.pieces)
            sheet.sudo().write(
                {
                    "worked_hours": float(engine.hours(worked)),
                    "working_week_hours": float(engine.hours(week.work_seconds())),
                    "scheduled_hours": float(engine.hours(week.scheduled_seconds)),
                    "overtime_35_hours": float(engine.hours(totals[engine.HEX35])),
                    "overtime_100_hours": float(engine.hours(totals[engine.HEX100])),
                    "night_hours": float(
                        engine.hours(totals[engine.NOCT] + totals[engine.NOCT_HEX])
                    ),
                    "holiday_hours": float(engine.hours(totals[engine.FERIADO])),
                    "rest_hours": float(engine.hours(totals[engine.DESCANSO])),
                    "pending_decisions": ", ".join(collector.missing_decisions)
                    or False,
                }
            )

    def _l10n_do_missing_rest_choices(self):
        """H-E2: the days with weekly-rest time whose worker's choice is not
        recorded (R46)."""
        self.ensure_one()
        lines = self.result_ids.filtered(lambda r: r.kind == engine.REST).line_id
        return sorted(
            set(lines.filtered(lambda line: not line.rest_choice).mapped("date"))
        )

    # Actions ---------------------------------------------------------------------

    def _l10n_do_check_draft(self):
        for sheet in self:
            if sheet.state != "borrador":
                raise UserError(
                    self.env._(
                        "The hours sheet %(sheet)s is not a draft: set it back to "
                        "draft first.",
                        sheet=sheet.name,
                    )
                )

    def action_load_attendances(self):
        """R40: replace the lines of a draft sheet with the employee's closed
        attendances of the week, cut at the week's limits."""
        self._l10n_do_check_draft()
        Line = self.env["l10n_do.payroll.hours.line"]
        for sheet in self:
            start, end = sheet._l10n_do_bounds()
            attendances = (
                self.env["hr.attendance"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", sheet.employee_id.id),
                        ("check_out", "!=", False),
                        ("check_in", "<", end),
                        ("check_out", ">", start),
                    ],
                    order="check_in",
                )
            )
            sheet.line_ids.with_context(**{SYSTEM: True}).unlink()
            Line.with_context(**{SYSTEM: True}).create(
                [
                    {
                        "sheet_id": sheet.id,
                        "start": max(attendance.check_in, start),
                        "end": min(attendance.check_out, end),
                        "source": "attendance",
                        "attendance_id": attendance.id,
                    }
                    for attendance in attendances
                ]
            )
            sheet._l10n_do_refresh()
        return True

    def action_approve(self):
        """R40, R46: a payroll officer approves a draft sheet; every day with
        weekly-rest time needs the worker's choice (H-E2)."""
        self._l10n_do_check_draft()
        for sheet in self:
            sheet._l10n_do_refresh()
            missing = sheet._l10n_do_missing_rest_choices()
            if missing:
                raise UserError(
                    self.env._(
                        "Record the choice of %(employee)s for the work on their "
                        "weekly rest of %(day)s: pay or compensatory rest (CT art. "
                        "164).",
                        employee=sheet.employee_id.name,
                        day=format_day(missing[0]),
                    )
                )
            sheet.write(
                {
                    "state": "aprobada",
                    "approved_by_id": self.env.user.id,
                    "approved_on": fields.Datetime.now(),
                }
            )
        return True

    def action_draft(self):
        """R40: an approved sheet goes back to draft while no confirmed payslip
        used it."""
        for sheet in self:
            done = sheet.line_ids.payslip_id.filtered(lambda p: p.state == "done")
            if done:
                raise UserError(
                    self.env._(
                        "The hours sheet %(sheet)s was paid by the confirmed payslip "
                        "%(payslip)s: it cannot go back to draft.",
                        sheet=sheet.name,
                        payslip=done[0].number or done[0].name,
                    )
                )
        self.write({"state": "borrador", "approved_by_id": False, "approved_on": False})
        return True

    def _l10n_do_update_paid(self):
        """R40: a sheet is paid when every one of its lines is on a confirmed
        payslip."""
        for sheet in self.filtered(lambda s: s.state in ("aprobada", "pagada")):
            paid = bool(sheet.line_ids) and all(
                line.payslip_id.state == "done" for line in sheet.line_ids
            )
            state = "pagada" if paid else "aprobada"
            if sheet.state != state:
                sheet.sudo().write({"state": state})

    # ORM -----------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        sheets = super().create(vals_list)
        sheets._l10n_do_refresh()
        return sheets

    def write(self, vals):
        if {"employee_id", "week_start", "company_id"} & set(vals):
            self._l10n_do_check_draft()
        res = super().write(vals)
        if {"line_ids", "employee_id", "week_start"} & set(vals):
            self._l10n_do_refresh()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        for sheet in self:
            if sheet.state != "borrador":
                raise UserError(self.env._("Only draft hours sheets can be deleted."))


class HoursLine(models.Model):
    """A worked interval of a sheet (R40)."""

    _name = "l10n_do.payroll.hours.line"
    _description = "Worked interval"
    _order = "start, id"

    sheet_id = fields.Many2one(
        "l10n_do.payroll.hours.sheet", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="sheet_id.company_id", store=True)
    employee_id = fields.Many2one(related="sheet_id.employee_id", store=True)
    state = fields.Selection(related="sheet_id.state")
    start = fields.Datetime(required=True)
    end = fields.Datetime(required=True)
    date = fields.Date(
        compute="_compute_date",
        store=True,
        help="The day the interval starts on, in the company's time zone: its "
        "hours count for that day.",
    )
    duration = fields.Float(string="Hours", compute="_compute_date", store=True)
    source = fields.Selection(
        [("attendance", "Attendance"), ("typed", "Typed")],
        required=True,
        default="typed",
        readonly=True,
    )
    attendance_id = fields.Many2one("hr.attendance", readonly=True, ondelete="set null")
    rest_hours = fields.Float(
        string="Weekly-rest hours", compute="_compute_rest_hours", digits=(16, 2)
    )
    rest_choice = fields.Selection(
        REST_CHOICES,
        string="Worker's choice",
        help="For work on the weekly rest: paid, or an equal rest in the following "
        "week (CT art. 164). There is no default.",
    )
    payslip_id = fields.Many2one(
        "hr.payslip", string="Paid by", readonly=True, ondelete="set null", index=True
    )

    @api.depends("start", "end", "sheet_id.company_id", "sheet_id.employee_id")
    def _compute_date(self):
        for line in self:
            if line.start and line.sheet_id:
                line.date = line.sheet_id._l10n_do_local(line.start).date()
            else:
                line.date = False
            line.duration = (
                (line.end - line.start).total_seconds() / 3600
                if line.start and line.end
                else 0.0
            )

    def _compute_rest_hours(self):
        for line in self:
            line.rest_hours = sum(
                line.sheet_id.result_ids.filtered(
                    lambda r, line=line: r.line_id == line and r.code == engine.DESCANSO
                ).mapped("hours")
            )

    @api.constrains("start", "end", "sheet_id")
    def _check_interval(self):
        for line in self:
            if line.end <= line.start:
                raise ValidationError(self.env._("An interval ends after it starts."))
            start, end = line.sheet_id._l10n_do_bounds()
            if line.start < start or line.end > end:
                raise ValidationError(
                    self.env._(
                        "An interval of the week of %(day)s lies between Monday "
                        "00:00 and Sunday 24:00 of that week.",
                        day=format_day(line.sheet_id.week_start),
                    )
                )
            overlap = line.sheet_id.line_ids.filtered(
                lambda other, line=line: other != line
                and other.start < line.end
                and other.end > line.start
            )
            if overlap:
                raise ValidationError(
                    self.env._("The intervals of a sheet do not overlap.")
                )

    def _l10n_do_guard(self):
        if self.env.context.get(SYSTEM):
            return
        self.sheet_id._l10n_do_check_draft()

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._l10n_do_guard()
        if not self.env.context.get(SYSTEM):
            lines.sheet_id._l10n_do_refresh()
        return lines

    def write(self, vals):
        if set(vals) - {"payslip_id"}:
            self._l10n_do_guard()
        res = super().write(vals)
        if {"start", "end"} & set(vals):
            self.sheet_id._l10n_do_refresh()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.env.context.get(SYSTEM):
            return
        for sheet in self.sheet_id:
            if sheet.state != "borrador":
                raise UserError(
                    self.env._(
                        "The hours sheet %(sheet)s is not a draft: set it back to "
                        "draft first.",
                        sheet=sheet.name,
                    )
                )


class HoursResult(models.Model):
    """Hours of a sheet by day, interval, kind of time and pay item
    (R41-R46)."""

    _name = "l10n_do.payroll.hours.result"
    _description = "Classified hours"
    _order = "date, code, id"

    sheet_id = fields.Many2one(
        "l10n_do.payroll.hours.sheet", required=True, ondelete="cascade", index=True
    )
    line_id = fields.Many2one(
        "l10n_do.payroll.hours.line", string="Interval", ondelete="cascade"
    )
    date = fields.Date(required=True)
    kind = fields.Selection(KINDS, string="Kind of time", required=True)
    code = fields.Selection(CODES, string="Pay item", required=True)
    hours = fields.Float(digits=(16, 2))
