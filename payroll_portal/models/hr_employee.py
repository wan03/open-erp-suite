# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models
from odoo.tools.misc import format_date


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    payroll_portal_archive_date = fields.Date(
        string="Archived on",
        readonly=True,
        copy=False,
        groups="hr.group_hr_user",
        help="The day this employee record was archived; the end date of a "
        "former employee who has no departure date.",
    )

    def write(self, vals):
        """R69: keep the day a record is archived; R72: forget it when the
        record is restored."""
        if "active" not in vals:
            return super().write(vals)
        if vals["active"]:
            changed = self.filtered(lambda employee: not employee.active)
            day = False
        else:
            changed = self.filtered("active")
            day = fields.Date.context_today(self)
        res = super().write(vals)
        if changed:
            changed.sudo().write({"payroll_portal_archive_date": day})
        return res

    def _payroll_portal_end_date(self):
        """R69: the departure date; for an archived record without one, the
        day it was archived."""
        self.ensure_one()
        employee = self.sudo()
        if employee.departure_date:
            return employee.departure_date
        if not employee.active:
            return employee.payroll_portal_archive_date
        return False

    def _payroll_portal_is_former(self, today):
        """R69: archived, or departed before ``today``."""
        self.ensure_one()
        employee = self.sudo()
        return not employee.active or bool(
            employee.departure_date and employee.departure_date < today
        )

    def _payroll_portal_notice(self, today):
        """R68, R71: why the payslips of this employee record are hidden in
        the portal ``today``, or False when they are shown."""
        self.ensure_one()
        if not self._payroll_portal_is_former(today):
            return False
        company = self.sudo().company_id
        policy = self.env["payroll.portal.former.policy"]._in_force(company, today)
        unavailable = self.env._(
            "Your payslips are not available at the moment. Ask Human Resources "
            "of %(company)s.",
            company=company.name,
        )
        if not policy:
            return unavailable
        if not policy.option_id.has_end:
            return False
        end_date = self._payroll_portal_end_date()
        if not end_date:
            # Archived before this module kept archive dates: the end is
            # unknown, so the access cannot be dated (see the PR's questions).
            return unavailable
        last_day = policy._last_day(end_date)
        if today <= last_day:
            return False
        return self.env._(
            "Your access to the payslips of %(company)s ended on %(date)s. You may "
            "ask Human Resources for copies.",
            company=company.name,
            date=format_date(self.env, last_day, date_format="dd/MM/yyyy"),
        )
