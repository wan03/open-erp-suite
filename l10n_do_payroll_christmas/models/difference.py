# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R30 of specs/l10n_do_payroll_statutory_pay.md: after December's regular
payslip is confirmed, each Christmas salary of the year is recomputed without
projection; a difference of at least 0.01 is listed with warning N-W2. A
positive difference can be paid by a complement; a negative one is shown and
never deducted (Q6)."""

from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.engine import money
from odoo.addons.l10n_do_payroll.models.lookup import Collector
from odoo.addons.l10n_do_payroll.models.statutory import format_amount

from .christmas import LEGAL

CENT = 0.01


class ChristmasDifference(models.Model):
    _name = "l10n_do.payroll.christmas.difference"
    _description = "Christmas salary difference"
    _order = "year desc, employee_id"

    employee_id = fields.Many2one(
        "hr.employee", required=True, readonly=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    year = fields.Integer(required=True, readonly=True)
    payslip_id = fields.Many2one(
        "hr.payslip",
        string="Christmas payslip",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    paid = fields.Float(digits="Payroll", readonly=True)
    recomputed = fields.Float(digits="Payroll", readonly=True)
    difference = fields.Float(digits="Payroll", readonly=True)
    # N-W2, in the language of whoever reads it.
    message = fields.Text(string="Warning", compute="_compute_message")
    complement_id = fields.Many2one("hr.payslip", string="Complement", readonly=True)

    @api.depends("employee_id", "year", "paid", "recomputed")
    def _compute_message(self):
        for line in self:
            line.message = self.env._(
                "The Christmas salary of %(employee)s for %(year)s was %(paid)s; "
                "with December's payslip it comes to %(recomputed)s.",
                employee=line.employee_id.name,
                year=line.year,
                paid=format_amount(line.paid),
                recomputed=format_amount(line.recomputed),
            )

    @api.model
    def _l10n_do_december_paid(self, employee, year):
        """Whether the regular payslip that ends December of ``year`` is
        confirmed."""
        end = date(year, 12, 31)
        return bool(
            self.env["hr.payslip"]
            .sudo()
            .search_count(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "regular"),
                    ("date_from", "<=", end),
                    ("date_to", ">=", end),
                ],
                limit=1,
            )
        )

    @api.model
    def _l10n_do_refresh(self, employee, year):
        """Recompute the Christmas salary of ``employee`` for ``year`` without
        projection, once December's regular payslip is confirmed, and list
        the difference with what the Christmas payslips paid (R30). When the
        recomputation cannot be made (a month without ordinary salary, a
        decision without answer), nothing is listed."""
        existing = self.search(
            [("employee_id", "=", employee.id), ("year", "=", year)]
        )
        christmas = employee._l10n_do_christmas_payslips(year).filtered(
            lambda p: p._l10n_do_is_christmas()
        )
        origin = christmas.filtered(lambda p: not p.l10n_do_christmas_complement)[:1]
        if not origin or not self._l10n_do_december_paid(employee, year):
            existing.unlink()
            return existing.browse()
        collector = Collector()
        salary = employee.l10n_do_christmas_salary(
            year,
            collector=collector,
            lookup_day=(origin.l10n_do_pay_date or origin.date_to).replace(day=1),
        )
        if collector.errors:
            return existing
        paid = employee._l10n_do_christmas_paid(year)[LEGAL]
        difference = money(salary.amount - paid)
        if abs(difference) < money(CENT):
            existing.unlink()
            return existing.browse()
        values = {
            "employee_id": employee.id,
            "company_id": origin.company_id.id,
            "year": year,
            "payslip_id": origin.id,
            "paid": float(paid),
            "recomputed": float(salary.amount),
            "difference": float(difference),
        }
        if existing:
            existing.write(values)
            return existing
        return self.create(values)

    def action_create_complement(self, pay_date=None):
        """R30, "Create complement": an off-cycle Christmas payslip of the
        difference, marked as complement, paid on ``pay_date`` (by default
        today, or the last day of the year when that is later)."""
        self.ensure_one()
        if self.difference <= 0:
            raise UserError(
                self.env._(
                    "A negative difference is not deducted from the employee's "
                    "pay."
                )
            )
        if self.complement_id and self.complement_id.state != "cancel":
            return self._l10n_do_open(self.complement_id)
        pay_date = pay_date or max(
            fields.Date.context_today(self), date(self.year, 12, 31)
        )
        complement = self.env["hr.payslip"]._l10n_do_christmas_new(
            self.employee_id, self.year, pay_date, origin=self.payslip_id
        )
        complement.compute_sheet()
        self.complement_id = complement
        return self._l10n_do_open(complement)

    def _l10n_do_open(self, payslip):
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": payslip.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
