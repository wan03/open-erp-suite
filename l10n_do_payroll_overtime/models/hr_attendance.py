# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""An attendance created, changed or deleted in the week of an hours sheet that
a confirmed payslip used (R49 of specs/l10n_do_payroll_statutory_pay.md): the
sheet is not touched; the change is recorded with the hours before and
after."""

from datetime import timedelta

from odoo import api, models

WATCHED = {"check_in", "check_out", "employee_id"}


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    def _l10n_do_paid_sheets(self):
        """The sheets of the attendance's employee that were loaded from
        attendances, that a confirmed payslip used, and whose week the
        attendance touches."""
        self.ensure_one()
        Sheet = self.env["l10n_do.payroll.hours.sheet"].sudo()
        if not self.employee_id or not self.check_in:
            return Sheet
        end = self.check_out or self.check_in
        sheets = Sheet.search(
            [
                ("employee_id", "=", self.employee_id.id),
                ("week_start", ">=", self.check_in.date() - timedelta(days=8)),
                ("week_start", "<=", end.date() + timedelta(days=1)),
            ]
        )
        return sheets.filtered(
            lambda sheet: sheet._l10n_do_paid_payslips()
            and "attendance" in sheet.line_ids.mapped("source")
            and sheet._l10n_do_bounds()[0] <= end
            and self.check_in < sheet._l10n_do_bounds()[1]
        )

    def _l10n_do_hours_before(self):
        """``{(attendance id, sheet id): (start, end) or None}``: the interval
        each paid sheet holds for each attendance, before a change."""
        before = {}
        Line = self.env["l10n_do.payroll.hours.line"].sudo()
        for attendance in self:
            lines = Line.search([("attendance_id", "=", attendance.id)])
            sheets = lines.sheet_id.filtered(
                lambda sheet: sheet._l10n_do_paid_payslips()
            )
            for sheet in sheets | attendance._l10n_do_paid_sheets():
                held = lines.filtered(lambda line, sheet=sheet: line.sheet_id == sheet)
                before[(attendance.id, sheet.id)] = (
                    (min(held.mapped("start")), max(held.mapped("end")))
                    if held
                    else None
                )
        return before

    def _l10n_do_hours_after(self, sheet):
        """The attendance's interval inside the sheet's week, or None."""
        self.ensure_one()
        if (
            not self.exists()
            or not self.check_out
            or self.employee_id != sheet.employee_id
        ):
            return None
        start, end = sheet._l10n_do_bounds()
        begin, finish = max(self.check_in, start), min(self.check_out, end)
        return (begin, finish) if finish > begin else None

    def _l10n_do_record_changes(self, before, deleted=False):
        """Record each paid sheet whose interval for an attendance is not what
        it was (R49)."""
        Sheet = self.env["l10n_do.payroll.hours.sheet"].sudo()
        Correction = self.env["l10n_do.payroll.hours.correction"].sudo()
        values = []
        for attendance in self:
            sheets = Sheet.browse(
                [sheet_id for att_id, sheet_id in before if att_id == attendance.id]
            )
            if not deleted:
                sheets |= attendance._l10n_do_paid_sheets()
            for sheet in sheets:
                old = before.get((attendance.id, sheet.id))
                new = None if deleted else attendance._l10n_do_hours_after(sheet)
                if old == new:
                    continue
                moment = (old or new)[0]
                paid = (
                    sheet.line_ids.filtered(
                        lambda line, attendance=attendance: line.attendance_id
                        == attendance
                        and line.payslip_id.state == "done"
                    ).payslip_id
                    or sheet._l10n_do_paid_payslips()
                )
                values.append(
                    {
                        "sheet_id": sheet.id,
                        "attendance_id": False if deleted else attendance.id,
                        "date": sheet._l10n_do_local(moment).date(),
                        "before_start": old[0] if old else False,
                        "before_end": old[1] if old else False,
                        "before_hours": _hours(old),
                        "after_start": new[0] if new else False,
                        "after_end": new[1] if new else False,
                        "after_hours": _hours(new),
                        "paid_payslip_id": paid.sorted("date_to")[-1:].id,
                    }
                )
        if values:
            Correction.create(values)

    @api.model_create_multi
    def create(self, vals_list):
        attendances = super().create(vals_list)
        attendances._l10n_do_record_changes({})
        return attendances

    def write(self, vals):
        if not WATCHED & set(vals):
            return super().write(vals)
        before = self._l10n_do_hours_before()
        res = super().write(vals)
        self._l10n_do_record_changes(before)
        return res

    def unlink(self):
        """R49: a deleted attendance of a paid week is recorded too."""
        self._l10n_do_record_changes(self._l10n_do_hours_before(), deleted=True)
        return super().unlink()


def _hours(interval):
    if not interval:
        return 0.0
    return (interval[1] - interval[0]).total_seconds() / 3600
