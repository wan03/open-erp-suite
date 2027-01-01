# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Attendance changed after its hours sheet was paid (R49 of
specs/l10n_do_payroll_statutory_pay.md): the paid sheet stays as it was, and
the change is recorded with the hours before and after, for the sheet and the
employee's next payslip to show. Nothing is paid or deducted by itself."""

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.figure import format_day

from . import hours as engine


class HoursCorrection(models.Model):
    _name = "l10n_do.payroll.hours.correction"
    _description = "Attendance changed after payment"
    _order = "date, id"

    sheet_id = fields.Many2one(
        "l10n_do.payroll.hours.sheet",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(related="sheet_id.company_id", store=True)
    employee_id = fields.Many2one(
        related="sheet_id.employee_id", store=True, index=True
    )
    attendance_id = fields.Many2one(
        "hr.attendance", readonly=True, ondelete="set null"
    )
    date = fields.Date(
        readonly=True, help="The day of the interval, in the company's time zone."
    )
    before_start = fields.Datetime(string="Start before", readonly=True)
    before_end = fields.Datetime(string="End before", readonly=True)
    before_hours = fields.Float(string="Hours before", readonly=True, digits=(16, 2))
    after_start = fields.Datetime(string="Start after", readonly=True)
    after_end = fields.Datetime(string="End after", readonly=True)
    after_hours = fields.Float(string="Hours after", readonly=True, digits=(16, 2))
    before_text = fields.Char(string="Interval before", compute="_compute_message")
    after_text = fields.Char(string="Interval after", compute="_compute_message")
    paid_payslip_id = fields.Many2one(
        "hr.payslip",
        string="Sheet paid by",
        readonly=True,
        ondelete="set null",
        help="The confirmed payslip that had used the sheet.",
    )
    reported_payslip_id = fields.Many2one(
        "hr.payslip",
        string="Reported on",
        readonly=True,
        ondelete="set null",
        help="The confirmed payslip that showed this change. Until there is one, "
        "each regular payslip or settlement of the employee shows it.",
    )
    message = fields.Text(compute="_compute_message")

    def _interval_text(self, start, end):
        """13:00–19:00 in the company's time zone, with the date of the end when
        it is another day; "none" without an interval."""
        if not start or not end:
            return self.env._("none")
        sheet = self.sheet_id
        begin = sheet._l10n_do_local(start)
        finish = sheet._l10n_do_local(end)
        if finish.date() != begin.date():
            return f"{begin:%H:%M}–{finish:%d/%m/%Y %H:%M}"
        return f"{begin:%H:%M}–{finish:%H:%M}"

    @api.depends(
        "sheet_id",
        "date",
        "before_start",
        "before_end",
        "before_hours",
        "after_start",
        "after_end",
        "after_hours",
        "paid_payslip_id",
    )
    @api.depends_context("lang")
    def _compute_message(self):
        for correction in self:
            sheet = correction.sheet_id
            correction.before_text = correction._interval_text(
                correction.before_start, correction.before_end
            )
            correction.after_text = correction._interval_text(
                correction.after_start, correction.after_end
            )
            if not sheet or not correction.date:
                correction.message = False
                continue
            payslip = correction.paid_payslip_id
            # H-W4
            correction.message = self.env._(
                "The attendance of %(employee)s of %(day)s changed after the "
                "payslip %(payslip)s paid the hours sheet of the week of "
                "%(week)s: before %(before)s hours (%(old)s), now %(after)s hours "
                "(%(new)s). Nothing was paid or deducted: decide whether an "
                "adjustment is due.",
                employee=sheet.employee_id.name,
                day=format_day(correction.date),
                payslip=(payslip.number or payslip.name) if payslip else "",
                week=format_day(sheet.week_start),
                before=engine.format_hours(correction.before_hours),
                old=correction.before_text,
                after=engine.format_hours(correction.after_hours),
                new=correction.after_text,
            )

    @api.model
    def _l10n_do_open(self, employee, company):
        """The changes of the employee not yet shown by a confirmed payslip
        (R49)."""
        return self.sudo().search(
            [
                ("employee_id", "=", employee.id),
                ("company_id", "=", company.id),
                "|",
                ("reported_payslip_id", "=", False),
                ("reported_payslip_id.state", "!=", "done"),
            ]
        )
