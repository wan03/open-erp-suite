# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The December run of R26 of specs/l10n_do_payroll_statutory_pay.md: a pay
run for a year and a pay date, with the employees whose Christmas salary is
due, and the option of R24 "pay one twelfth without the cap"."""

from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.ordinary_salary import month_start

REGULAR_KINDS = ("monthly", "fortnightly")


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"

    l10n_do_christmas = fields.Boolean(
        string="Christmas payroll", readonly=True, index=True
    )
    l10n_do_christmas_year = fields.Integer(
        string="Year of the Christmas salary",
        default=lambda self: self._default_l10n_do_christmas_year(),
    )
    l10n_do_pay_date = fields.Date(
        string="Pay date",
        help="The day the Christmas salary is paid: by 20 December at the "
        "latest (CT art. 220).",
    )
    l10n_do_christmas_uncapped = fields.Boolean(
        string="Pay one twelfth without the cap",
        default=lambda self: self._default_l10n_do_christmas_uncapped(),
        help="For each employee whose Christmas salary is limited to five "
        "minimum wages, the additional Christmas salary pays the rest of one "
        "twelfth of the year's ordinary salary (by agreement, CT art. 219).",
    )

    @api.model
    def _default_l10n_do_christmas_uncapped(self):
        return self.env.company.sudo().l10n_do_christmas_uncapped

    @api.model
    def _default_l10n_do_christmas_year(self):
        return fields.Date.context_today(self).year

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._l10n_do_christmas_dates(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._l10n_do_christmas_dates(vals)
        return super().write(vals)

    @staticmethod
    def _l10n_do_christmas_dates(vals):
        """The run's period is its pay date: its payslips belong to the pay
        date's month (R8) and so does its entry (H3 R86)."""
        if vals.get("l10n_do_pay_date"):
            vals["date_start"] = vals["l10n_do_pay_date"]
            vals["date_end"] = vals["l10n_do_pay_date"]

    # R26: who is paid -------------------------------------------------------------

    def _l10n_do_christmas_candidates(self):
        """The employees of the run's company whose Christmas salary of the
        run's year the run pays: those employed that year on a Dominican
        regular structure who have no confirmed Christmas salary for it yet,
        without those who left before the pay date unless decision D13 in
        force at their exit says ``en_diciembre`` (R26, R27). An exit in the
        year that D13 sends to the settlement is left to it."""
        self.ensure_one()
        year, pay_date = self.l10n_do_christmas_year, self.l10n_do_pay_date
        start, end = date(year, 1, 1), date(year, 12, 31)
        Decision = self.env["l10n_do.payroll.decision"]
        employees = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search([("company_id", "=", self.company_id.id)], order="name, id")
        )
        present = self.slip_ids.filtered(lambda p: p.state != "cancel").employee_id
        result = self.env["hr.employee"]
        for employee in employees - present:
            versions = employee._l10n_do_contract_versions().filtered(
                lambda v: v.date_start <= end
                and (not v.date_end or v.date_end >= start)
                and v.struct_id
                and v.struct_id._l10n_do_kind() in REGULAR_KINDS
            )
            if not versions:
                continue
            if employee._l10n_do_christmas_payslips(year):
                continue
            left = employee.l10n_do_employment_end(end)
            if left and left < pay_date:
                option = Decision.l10n_do_get_decision(
                    "D13", month_start(left), self.company_id
                )
                if option != "en_diciembre":
                    continue
            result |= employee
        return result

    def action_l10n_do_christmas_add(self, employees=None):
        """Add a Christmas payslip for each employee due (R26), or for
        ``employees``, and compute them; a payslip whose computation stops
        stays in draft and is listed."""
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._("The run is closed."))
        if not (self.l10n_do_christmas_year and self.l10n_do_pay_date):
            raise UserError(
                self.env._("Give the year and the pay date of the Christmas salary.")
            )
        if employees is None:
            employees = self._l10n_do_christmas_candidates()
        Payslip = self.env["hr.payslip"]
        payslips = Payslip.browse()
        for employee in employees:
            payslips |= Payslip._l10n_do_christmas_new(
                employee,
                self.l10n_do_christmas_year,
                self.l10n_do_pay_date,
                run=self,
            )
        failed = payslips._l10n_do_compute_each()
        return self._l10n_do_christmas_report(
            failed,
            self.env._(
                "%(count)s Christmas payslips added.", count=len(payslips) - len(failed)
            ),
        )

    def action_l10n_do_confirm(self):
        """A Christmas run confirms the payslips that compute without errors
        and lists the others, with what stops them."""
        if not any(self.mapped("l10n_do_christmas")):
            return super().action_l10n_do_confirm()
        self.ensure_one()
        pending = self._l10n_do_slips("write").filtered(
            lambda p: p.state in ("draft", "verify")
        )
        failed = pending._l10n_do_compute_each()
        ready = pending.filtered(
            lambda p: p not in failed and not p.l10n_do_error_count
        )
        ready.with_context(without_compute_sheet=True).action_payslip_done()
        self._l10n_do_post()
        for payslip in pending.filtered(
            lambda p: p not in ready and p not in failed
        ):
            failed[payslip] = "\n".join(
                f"{check.code}: {check.message}"
                for check in payslip.l10n_do_check_ids
                if check.severity == "error"
            )
        return self._l10n_do_christmas_report(
            failed, self.env._("%(count)s payslips confirmed.", count=len(ready))
        )

    def _l10n_do_christmas_report(self, failed, message):
        if not failed:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "success",
                    "message": message,
                    "next": {"type": "ir.actions.client", "tag": "soft_reload"},
                },
            }
        lines = "\n".join(
            f"{payslip.employee_id.name}: {reason}"
            for payslip, reason in failed.items()
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "warning",
                "sticky": True,
                "title": message,
                "message": self.env._(
                    "These payslips stay in draft:\n%(lines)s", lines=lines
                ),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    def _l10n_do_compute_each(self):
        """Compute each payslip on its own; return {payslip: message} of
        those whose computation stopped, which are left as they were."""
        failed = {}
        for payslip in self:
            try:
                with self.env.cr.savepoint():
                    payslip.compute_sheet()
            except UserError as error:
                failed[payslip] = str(error.args[0] if error.args else error)
        return failed
