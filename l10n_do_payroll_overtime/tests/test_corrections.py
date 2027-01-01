# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R49 of specs/l10n_do_payroll_statutory_pay.md (issue #347): attendance
created, changed or deleted after its hours sheet was paid. The sheet stays as
paid; the change is recorded with the hours before and after, and shown on the
sheet and on the employee's next regular payslip or settlement (H-W4). Nothing
is paid or deducted by itself. Acceptance test C17."""

from odoo import Command
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase, utc_of
from .test_overtime import C1

WEDNESDAY_AFTERNOON = 5  # C1's Wednesday 13:00-19:00
FRIDAY_AFTERNOON = 9  # C1's Friday 13:00-17:00


def expected(payslip, day, before, old, after, new):
    return (
        f"La asistencia de Eva Turnos Rosario del {day} cambió después de que "
        f"la nómina {payslip.number or payslip.name} pagó la hoja de la semana "
        f"del 02/03/2026: antes {before} horas ({old}), ahora {after} horas "
        f"({new}). No se pagó ni se descontó nada: decida si corresponde un "
        "ajuste."
    )


@tagged("post_install", "-at_install")
class TestCorrections(DoOvertimeCase):
    def setUp(self):
        super().setUp()
        self.week, self.march, self.attendances = self.paid_week(
            self.eva, D(2026, 3, 2), C1
        )

    def messages(self, record):
        return record.with_context(lang="es_DO").mapped("message")

    def test_c17_changed_attendance(self):
        """C17 (R49): Wednesday's 13:00-19:00 becomes 13:00-20:00: the sheet
        stays paid with its intervals and lists the change, 6 hours before and
        7 after; the March payslip is unchanged; the April payslip shows H-W4
        and pays no overtime; once April is confirmed, May shows nothing."""
        self.assertAmounts(self.march, {"DO_HEX35": 2025.00})
        self.assertEqual(self.week.state, "pagada")
        intervals = sorted((line.start, line.end) for line in self.week.line_ids)
        self.attendances[WEDNESDAY_AFTERNOON].check_out = utc_of(
            D(2026, 3, 4), "20:00"
        )
        self.assertEqual(self.week.state, "pagada")
        self.assertEqual(
            sorted((line.start, line.end) for line in self.week.line_ids), intervals
        )
        self.assertEqual(self.week.overtime_35_hours, 6.0)
        self.assertAmounts(self.march, {"DO_HEX35": 2025.00})
        correction = self.week.correction_ids
        self.assertEqual(len(correction), 1)
        self.assertEqual(correction.date, D(2026, 3, 4))
        self.assertEqual((correction.before_hours, correction.after_hours), (6.0, 7.0))
        self.assertEqual(correction.paid_payslip_id, self.march)
        self.assertEqual(
            correction.attendance_id, self.attendances[WEDNESDAY_AFTERNOON]
        )
        message = expected(
            self.march, "04/03/2026", 6, "13:00–19:00", 7, "13:00–20:00"
        )
        self.assertEqual(self.messages(correction), [message])
        self.assertEqual(
            self.week.with_context(lang="es_DO").correction_warning, message
        )
        april = self.payslip(self.eva, 2026, 4, compute=False)
        april.with_context(lang="es_DO").compute_sheet()
        self.assertEqual(self.checks(april, "H-W4").mapped("message"), [message])
        self.assertEqual(self.checks(april, "H-W4").severity, "warning")
        self.assertAmounts(april, {"DO_HEX35": None})
        self.assertEqual(april.l10n_do_hours_correction_ids, correction)
        april.action_payslip_done()
        self.assertEqual(april.state, "done")
        self.assertEqual(correction.reported_payslip_id, april)
        may = self.payslip(self.eva, 2026, 5)
        self.assertFalse(self.checks(may, "H-W4"))
        self.assertFalse(may.l10n_do_hours_correction_ids)

    def test_r49_shown_until_a_confirmed_payslip_shows_it(self):
        """R49: a draft payslip that showed the change and was cancelled does
        not close it: the next payslip shows it again."""
        self.attendances[WEDNESDAY_AFTERNOON].check_out = utc_of(
            D(2026, 3, 4), "20:00"
        )
        april = self.payslip(self.eva, 2026, 4)
        self.assertTrue(self.checks(april, "H-W4"))
        april.action_payslip_cancel()
        again = self.payslip(self.eva, 2026, 4)
        self.assertTrue(self.checks(again, "H-W4"))

    def test_c17_deleted_attendance(self):
        """C17 (R49): deleting Friday's 13:00-17:00 gives 4 hours before and 0
        after, "ninguno"."""
        self.attendances[FRIDAY_AFTERNOON].unlink()
        correction = self.week.correction_ids
        self.assertEqual(len(correction), 1)
        self.assertEqual((correction.before_hours, correction.after_hours), (4.0, 0.0))
        self.assertFalse(correction.attendance_id)
        self.assertEqual(
            self.messages(correction),
            [expected(self.march, "06/03/2026", 4, "13:00–17:00", 0, "ninguno")],
        )
        self.assertEqual(len(self.week.line_ids), 11, "the paid sheet is kept")

    def test_r49_new_attendance_in_a_paid_week(self):
        """R49: an attendance added on Sunday 2026-03-08 08:00-12:00 of the paid
        week: 0 hours before ("ninguno"), 4 after; one that crosses midnight
        reads with the date of its end."""
        self.attend(self.eva, D(2026, 3, 8), "08:00", "12:00")
        self.attend(self.eva, D(2026, 3, 7), "22:00", "02:00")
        corrections = self.week.correction_ids.sorted("date")
        self.assertEqual(
            self.messages(corrections),
            [
                expected(
                    self.march,
                    "07/03/2026",
                    0,
                    "ninguno",
                    4,
                    "22:00–08/03/2026 02:00",
                ),
                expected(self.march, "08/03/2026", 0, "ninguno", 4, "08:00–12:00"),
            ],
        )

    def test_r49_nothing_recorded_when_nothing_changes(self):
        """R49: a write that keeps the times, a change in a week without a
        paid sheet and an attendance of another employee record nothing."""
        attendance = self.attendances[WEDNESDAY_AFTERNOON]
        attendance.check_out = attendance.check_out
        other = self.attend(self.eva, D(2026, 3, 10), "08:00", "12:00")
        other.check_out = utc_of(D(2026, 3, 10), "13:00")
        self.attend(self.nico, D(2026, 3, 4), "08:00", "12:00")
        self.assertFalse(self.env["l10n_do.payroll.hours.correction"].search([]))

    def test_c17_offcycle_shows_no_change(self):
        """C17 (R47, R49): an off-cycle payslip in April does not show the
        change; a settlement does."""
        self.attendances[WEDNESDAY_AFTERNOON].check_out = utc_of(
            D(2026, 3, 4), "20:00"
        )
        off = self.offcycle(self.eva, D(2026, 4, 10), inputs={"DO_COM": 1000.0})
        self.assertFalse(self.checks(off, "H-W4"))
        self.assertFalse(off.l10n_do_hours_correction_ids)
        settlement = self.offcycle(
            self.eva,
            D(2026, 4, 10),
            period=(D(2026, 4, 1), D(2026, 4, 10)),
            kind="settlement",
        )
        self.assertTrue(self.checks(settlement, "H-W4"))

    def test_r49_attendance_user_can_correct(self):
        """R49, R90: an attendance user who corrects an attendance records the
        change without access to the payroll records."""
        user = self.env["res.users"].create(
            {
                "name": "Supervisora de asistencia de prueba",
                "login": "asistencia_prueba",
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
                "group_ids": [
                    Command.set(
                        self.env.ref("hr_attendance.group_hr_attendance_user").ids
                    )
                ],
            }
        )
        self.attendances[WEDNESDAY_AFTERNOON].with_user(user).check_out = utc_of(
            D(2026, 3, 4), "20:00"
        )
        correction = self.week.correction_ids
        self.assertEqual(len(correction), 1)
        self.assertEqual(correction.create_uid, user)
