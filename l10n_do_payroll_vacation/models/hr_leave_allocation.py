# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Allocations of "Vacaciones": the service year and the rule of each one
(R51), the opening balance (R52) and the pending vacations (R60 a)."""

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec
from odoo.addons.l10n_do_payroll.models.statutory import format_days

RULES = [
    ("14", "14 days (anniversaries 1 to 4)"),
    ("18", "18 days (from the 5th anniversary)"),
    ("opening", "Opening balance"),
]
PAYROLL_MANAGER = "payroll.group_payroll_manager"
# R60 (a): a vacation acquired more than six months ago and not taken.
PENDING_MONTHS = 6


class HrLeaveAllocation(models.Model):
    _inherit = "hr.leave.allocation"

    l10n_do_vacation = fields.Boolean(
        related="holiday_status_id.l10n_do_vacation", string="Dominican vacation"
    )
    l10n_do_vacation_rule = fields.Selection(
        RULES,
        string="Vacation rule",
        readonly=True,
        copy=False,
        help="The rule that gave these vacation days: the yearly vacation of "
        "Labour Code art. 177 on an anniversary of service, or the days "
        "acquired before this payroll was used.",
    )
    l10n_do_service_year = fields.Integer(
        string="Anniversary",
        readonly=True,
        copy=False,
        help="The number of the anniversary of service that completed the year.",
    )
    l10n_do_service_year_start = fields.Date(
        string="Service year from", readonly=True, copy=False
    )
    l10n_do_service_year_end = fields.Date(
        string="Service year to", readonly=True, copy=False
    )
    l10n_do_vacation_note = fields.Text(
        string="Note on the balance",
        copy=False,
        help="Where the days of the opening balance come from.",
    )
    l10n_do_vacation_remaining = fields.Float(
        string="Days not taken",
        digits=(16, 2),
        compute="_compute_l10n_do_vacation_pending",
        help="The days of this allocation not taken yet; vacations take the "
        "oldest days first.",
    )
    l10n_do_vacation_pending = fields.Boolean(
        string="Pending vacation",
        compute="_compute_l10n_do_vacation_pending",
        search="_search_l10n_do_vacation_pending",
    )
    l10n_do_vacation_pending_message = fields.Char(
        string="Warning", compute="_compute_l10n_do_vacation_pending"
    )

    # R52: the opening balance -------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("l10n_do_vacation_rule") == "opening" for vals in vals_list):
            self._l10n_do_check_manager()
        return super().create(vals_list)

    def write(self, vals):
        if (
            "l10n_do_vacation_rule" in vals or "l10n_do_vacation_note" in vals
        ) and (
            vals.get("l10n_do_vacation_rule") == "opening"
            or self.filtered(lambda a: a.l10n_do_vacation_rule == "opening")
        ):
            self._l10n_do_check_manager()
        return super().write(vals)

    def _l10n_do_check_manager(self):
        """R52, R90: only a payroll manager records an opening balance."""
        if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
            raise AccessError(
                self.env._("Only payroll managers record an opening vacation balance.")
            )

    @api.constrains(
        "l10n_do_vacation_rule",
        "l10n_do_vacation_note",
        "employee_id",
        "holiday_status_id",
    )
    def _check_l10n_do_opening(self):
        """R52: an opening balance is a "Vacaciones" allocation with a note, one
        per employee."""
        for allocation in self.filtered(lambda a: a.l10n_do_vacation_rule == "opening"):
            if not allocation.holiday_status_id.l10n_do_vacation:
                raise ValidationError(
                    self.env._(
                        "An opening vacation balance is an allocation of vacation."
                    )
                )
            if not (allocation.l10n_do_vacation_note or "").strip():
                raise ValidationError(
                    self.env._("Say where the days of the opening balance come from.")
                )
            others = self.sudo().search_count(
                [
                    ("id", "!=", allocation.id),
                    ("employee_id", "=", allocation.employee_id.id),
                    ("l10n_do_vacation_rule", "=", "opening"),
                    ("state", "!=", "refuse"),
                ]
            )
            if others:
                raise ValidationError(
                    self.env._(
                        "%(employee)s already has an opening vacation balance.",
                        employee=allocation.employee_id.name,
                    )
                )

    # R60 (a): pending vacations -----------------------------------------------------

    @api.model
    def _l10n_do_remaining(self, employees, day):
        """The days not taken on ``day`` of each approved "Vacaciones"
        allocation of ``employees`` acquired by then, the oldest days taken
        first: {allocation: days}."""
        Allocation = self.sudo()
        Leave = self.env["hr.leave"].sudo()
        result = {}
        for employee in employees:
            allocations = Allocation.search(
                [
                    ("employee_id", "=", employee.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "=", "validate"),
                    ("date_from", "<=", day),
                ],
                order="date_from, id",
            )
            if not allocations:
                continue
            taken = sum(
                (
                    dec(leave.number_of_days)
                    for leave in Leave.search(
                        [
                            ("employee_id", "=", employee.id),
                            ("holiday_status_id.l10n_do_vacation", "=", True),
                            ("state", "=", "validate"),
                            ("request_date_from", "<=", day),
                        ]
                    )
                ),
                ZERO,
            )
            for allocation in allocations:
                days = dec(allocation.number_of_days)
                used = min(days, taken)
                taken -= used
                result[allocation] = days - used
        return result

    @api.model
    def l10n_do_pending_vacations(self, day):
        """R60 (a): the vacations acquired more than six months before ``day``
        and not fully taken: {allocation: days not taken}."""
        employees = (
            self.sudo()
            .search(
                [
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "=", "validate"),
                    ("date_from", "<", day - relativedelta(months=PENDING_MONTHS)),
                ]
            )
            .employee_id
        )
        return {
            allocation: days
            for allocation, days in self._l10n_do_remaining(employees, day).items()
            if days > ZERO
            and allocation.date_from + relativedelta(months=PENDING_MONTHS) < day
        }

    def _l10n_do_pending_message(self, days):
        self.ensure_one()
        return self.env._(
            "%(employee)s has %(days)s vacation days acquired on %(date)s not taken "
            "after six months (Labour Code art. 188).",
            employee=self.employee_id.name,
            days=format_days(days),
            date=self.date_from.strftime("%d/%m/%Y"),
        )

    def _l10n_do_day(self):
        return self.env.context.get("l10n_do_date") or fields.Date.context_today(self)

    @api.depends("number_of_days", "date_from", "employee_id", "state")
    @api.depends_context("l10n_do_date")
    def _compute_l10n_do_vacation_pending(self):
        day = self._l10n_do_day()
        vacations = self.filtered(lambda a: a.holiday_status_id.l10n_do_vacation)
        remaining = self._l10n_do_remaining(vacations.employee_id, day)
        for allocation in self:
            days = remaining.get(allocation, ZERO)
            pending = (
                allocation in vacations
                and days > ZERO
                and allocation.date_from
                and allocation.date_from + relativedelta(months=PENDING_MONTHS) < day
            )
            allocation.l10n_do_vacation_remaining = float(days)
            allocation.l10n_do_vacation_pending = bool(pending)
            allocation.l10n_do_vacation_pending_message = (
                "V-W2: " + allocation._l10n_do_pending_message(days)
                if pending
                else False
            )

    def _search_l10n_do_vacation_pending(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise ValidationError(
                self.env._("Unsupported search on pending vacations.")
            )
        ids = [a.id for a in self.l10n_do_pending_vacations(self._l10n_do_day())]
        positive = (operator == "=") == value
        return [("id", "in" if positive else "not in", ids)]
