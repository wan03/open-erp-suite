# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Employee and version data of section D of specs/l10n_do_payroll.md (R28,
R32-R36) and the version helpers of R100."""

import re
from datetime import timedelta

from stdnum.do import cedula as stdnum_cedula

from odoo import api, fields, models
from odoo.exceptions import AccessError

PAYROLL_USER = "payroll.group_payroll_user"
PAYROLL_MANAGER = "payroll.group_payroll_manager"
# A cédula or an NSS typed with dashes or spaces: only those are taken out.
DIGITS_WITH_SEPARATORS = re.compile(r"^[\d\s.\-]+$")


def only_digits(value):
    """The digits of an identity number typed with dashes, dots or spaces (R28);
    any other value is kept as typed."""
    if value and isinstance(value, str) and DIGITS_WITH_SEPARATORS.match(value):
        return re.sub(r"\D", "", value)
    return value


def normalise_identity(vals):
    for name in ("identification_id", "ssnid"):
        if name in vals:
            vals[name] = only_digits(vals[name])
    return vals


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    l10n_do_contributes = fields.Boolean(
        string="Contributes to Social Security",
        default=True,
        groups="hr.group_hr_user",
        help="Clear it only for a foreign worker without legal residence: such a "
        "worker is registered with the TSS and pays ISR and INFOTEP, but no SFS, "
        "AFP or SRL.",
    )
    l10n_do_dependant_ids = fields.One2many(
        "l10n_do.payroll.dependant",
        "employee_id",
        string="Additional dependants",
        groups=PAYROLL_USER,
    )
    l10n_do_withholding_agent_ids = fields.One2many(
        "l10n_do.payroll.withholding.agent",
        "employee_id",
        string="ISR withholding agent",
        groups=PAYROLL_USER,
    )
    l10n_do_credit_ids = fields.One2many(
        "l10n_do.payroll.isr.credit",
        "employee_id",
        string="ISR credits",
        groups=PAYROLL_USER,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            normalise_identity(vals)
        return super().create(vals_list)

    def write(self, vals):
        return super().write(normalise_identity(vals))

    def l10n_do_cedula_is_valid(self):
        """Whether the cédula has 11 digits and a valid check digit (R28)."""
        self.ensure_one()
        number = self.sudo().identification_id
        return bool(
            number
            and len(number) == 11
            and number.isdigit()
            and stdnum_cedula.is_valid(number)
        )

    def l10n_do_dependant_count(self, day):
        """The number of additional dependants whose dates cover ``day`` (R33)."""
        self.ensure_one()
        return len(
            self.sudo().l10n_do_dependant_ids.filtered(
                lambda d: d.date_start <= day and (not d.date_end or d.date_end >= day)
            )
        )

    def l10n_do_withholding_agent(self, day):
        """The withholding-agent row in force on ``day`` (R34); an empty record
        means this is the only employer."""
        self.ensure_one()
        rows = self.sudo().l10n_do_withholding_agent_ids.filtered(
            lambda r: r.date_from <= day
        )
        return rows.sorted(lambda r: (r.date_from, r.id))[-1:]


class HrVersion(models.Model):
    _inherit = "hr.version"

    l10n_do_min_wage_exception = fields.Text(
        string="Reason for the minimum wage exception",
        groups="hr.group_hr_user",
        tracking=True,
        help="Why this version may pay less than the minimum wage. Only payroll "
        "managers set it.",
    )
    l10n_do_tss_income_type = fields.Selection(
        [],
        string="TSS income type",
        groups="hr.group_hr_user",
        help="The type of income reported to the TSS. Its values come with the TSS "
        "file module.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            normalise_identity(vals)
            if vals.get("l10n_do_min_wage_exception"):
                self._l10n_do_check_exception_rights()
        return super().create(vals_list)

    def write(self, vals):
        if "l10n_do_min_wage_exception" in vals and any(
            (version.sudo().l10n_do_min_wage_exception or False)
            != (vals["l10n_do_min_wage_exception"] or False)
            for version in self
        ):
            self._l10n_do_check_exception_rights()
        return super().write(normalise_identity(vals))

    @api.model
    def _l10n_do_check_exception_rights(self):
        """R36, R92: only payroll managers set a minimum-wage exception."""
        if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
            raise AccessError(
                self.env._(
                    "Only payroll managers can set a reason for paying less than "
                    "the minimum wage."
                )
            )

    # Helpers for later items (R100) -----------------------------------------------

    def l10n_do_daily_rate(self, day):
        """Monthly wage ÷ the daily divisor in force on ``day`` (Reg. 258-93 art.
        32 d)."""
        self.ensure_one()
        divisor = self.env["base.time.parameter"].l10n_do_get_figure(
            "DO_DIVISOR_DIARIO", day, self.company_id
        )
        return self.sudo().wage / divisor

    def l10n_do_weekly_hours(self):
        """The hours a week of the version's schedule (R67, R71)."""
        self.ensure_one()
        calendar = self.resource_calendar_id
        hours = sum(
            attendance.hour_to - attendance.hour_from
            for attendance in calendar.attendance_ids.filtered(
                lambda a: a.day_period != "lunch" and not a.display_type
            )
        )
        return hours / 2 if calendar.two_weeks_calendar else hours

    def l10n_do_working_day_hours(self):
        """The hours of the normal working day: the longest day of the version's
        schedule (8 on the 44-hour schedule, whose Saturday is shorter)."""
        # TODO(question 6 of the PR): longest day, or the schedule's average day?
        self.ensure_one()
        calendar = self.resource_calendar_id
        hours = {}
        for attendance in calendar.attendance_ids.filtered(
            lambda a: a.day_period != "lunch" and not a.display_type
        ):
            day = (attendance.week_type, attendance.dayofweek)
            hours[day] = hours.get(day, 0.0) + attendance.hour_to - attendance.hour_from
        return max(hours.values()) if hours else calendar.hours_per_day

    def l10n_do_hourly_rate(self, day):
        """Daily rate ÷ hours of the normal working day (Reg. 258-93 art. 34 d)."""
        self.ensure_one()
        return self.l10n_do_daily_rate(day) / self.l10n_do_working_day_hours()

    def l10n_do_service_start(self):
        """The first day of service: the start of the earliest version of an
        unbroken run of the employee's versions that ends with this one."""
        self.ensure_one()
        version = self.sudo()
        versions = (
            self.env["hr.version"]
            .sudo()
            .search([("employee_id", "=", version.employee_id.id)])
            .filtered("date_start")
            .sorted("date_start")
        )
        start = version.date_start
        earlier = versions.filtered(lambda v: v.date_start < version.date_start)
        for previous in reversed(earlier):
            if previous.date_end and previous.date_end + timedelta(days=1) < start:
                break
            start = min(start, previous.date_start)
        return start
