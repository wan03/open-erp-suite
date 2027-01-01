# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The employee's vacation: the days earned on each anniversary (R51) and the
balance."""

import logging
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec
from odoo.addons.l10n_do_payroll.models.statutory import anniversary, service

from .hr_leave import VacationDays

_logger = logging.getLogger(__name__)

ONE_DAY = timedelta(days=1)
# R51, CT art. 177: 14 working days after each of the first four years of
# service, 18 from the fifth anniversary.
SHORT_DAYS = 14
LONG_DAYS = 18
LONG_FROM = 5
# How far back a late run of the daily job looks (R51).
CATCH_UP_DAYS = 366
LAST_RUN = "l10n_do_payroll_vacation.entitlement_last_day"


def entitlement_days(number):
    """R51: the days earned on the anniversary ``number``."""
    return LONG_DAYS if number >= LONG_FROM else SHORT_DAYS


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # R51: the yearly entitlement ---------------------------------------------------

    def _l10n_do_dominican_version(self, day):
        """The employee's version in force on ``day`` on a Dominican structure,
        or None."""
        self.ensure_one()
        version = self.sudo().l10n_do_version_on(day)
        if not version or (version.date_end and version.date_end < day):
            return None
        if not version.struct_id or not version.struct_id._l10n_do_kind():
            return None
        return version

    @api.model
    def l10n_do_create_vacation_allocations(self, day, employees=None):
        """R51: for each employee whose ``day`` is an anniversary of the service
        start (R3), an approved "Vacaciones" allocation of the service year
        just completed: 14 days at anniversaries 1 to 4, 18 from the 5th. It
        has no end (CT art. 182). Running it again for the same day creates
        nothing more. Returns the allocations created."""
        Allocation = self.env["hr.leave.allocation"].sudo()
        leave_type = self.env["hr.leave.type"]._l10n_do_vacation_type()
        eve = day - ONE_DAY
        if employees is None:
            companies = (
                self.env["res.company"]
                .sudo()
                .search([])
                .filtered(lambda c: c.country_id.code == "DO")
            )
            employees = self.sudo().search(
                [("company_id", "in", companies.ids)], order="id"
            )
        created = Allocation
        for employee in employees.sudo():
            version = employee._l10n_do_dominican_version(eve)
            if not version:
                continue
            start = version.l10n_do_service_start()
            served = service(start, eve)
            if served.years < 1 or served.months or served.days:
                continue
            year_start = anniversary(start, served.years - 1)
            if Allocation.search_count(
                [
                    ("employee_id", "=", employee.id),
                    ("holiday_status_id", "=", leave_type.id),
                    ("l10n_do_vacation_rule", "in", ("14", "18")),
                    ("l10n_do_service_year_start", "=", year_start),
                    ("state", "!=", "refuse"),
                ]
            ):
                continue
            days = entitlement_days(served.years)
            allocation = Allocation.with_context(mail_create_nolog=True).create(
                {
                    "holiday_status_id": leave_type.id,
                    "employee_id": employee.id,
                    "allocation_type": "regular",
                    "number_of_days": days,
                    "date_from": day,
                    "l10n_do_vacation_rule": str(days),
                    "l10n_do_service_year": served.years,
                    "l10n_do_service_year_start": year_start,
                    "l10n_do_service_year_end": eve,
                }
            )
            if allocation.state != "validate":
                allocation._action_validate()
            created |= allocation
        return created

    @api.model
    def _cron_l10n_do_vacation_entitlement(self):
        """R51: the daily job. It runs every day not run yet since the last run
        (at most a year back), so that a late run creates the same allocations
        as runs on time."""
        today = fields.Date.context_today(self)
        Param = self.env["ir.config_parameter"].sudo()
        last = fields.Date.to_date(Param.get_param(LAST_RUN) or False)
        day = max(last + ONE_DAY, today - timedelta(CATCH_UP_DAYS)) if last else today
        while day <= today:
            created = self.l10n_do_create_vacation_allocations(day)
            if created:
                _logger.info("Vacation earned on %s: %d allocations", day, len(created))
            day += ONE_DAY
        Param.set_param(LAST_RUN, fields.Date.to_string(today))

    # Balance ---------------------------------------------

    def l10n_do_vacation_balance(self, day=None, exclude=None):
        """The vacation days acquired by ``day`` (all by default) and not taken
        by an approved or requested vacation, other than ``exclude``."""
        self.ensure_one()
        domain = [
            ("employee_id", "=", self.id),
            ("holiday_status_id.l10n_do_vacation", "=", True),
            ("state", "=", "validate"),
        ]
        if day:
            domain.append(("date_from", "<=", day))
        allocations = self.env["hr.leave.allocation"].sudo().search(domain)
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("holiday_status_id.l10n_do_vacation", "=", True),
                    ("state", "in", ("confirm", "validate1", "validate")),
                ]
            )
        )
        if exclude:
            leaves -= exclude
        acquired = sum((dec(a.number_of_days) for a in allocations), ZERO)
        taken = sum((dec(leave.number_of_days) for leave in leaves), ZERO)
        return acquired - taken

    # R53: the end of a vacation -----------------------------------------------------

    def l10n_do_vacation_end_date(self, start, days, d18=None):
        """R53: the last day of a vacation of ``days`` vacation days from
        ``start`` on the employee's schedule, a short Saturday counting as
        ``d18`` says (the company's answer when not given)."""
        self.ensure_one()
        version = self.sudo().l10n_do_version_on(start)
        calendar = (
            version.resource_calendar_id if version else None
        ) or self.sudo().resource_calendar_id
        counter = VacationDays(calendar)
        if d18 is None:
            d18 = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                "D18", start, self.sudo().company_id
            )
        return counter.end_date(start, days, d18)
