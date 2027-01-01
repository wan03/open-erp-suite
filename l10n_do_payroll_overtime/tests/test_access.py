# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R90 and acceptance test A8 of specs/l10n_do_payroll_statutory_pay.md for
the hours sheets: an HR user, an accountant or an attendance user reads no
sheet; a payroll officer reads and approves one; attendance users keep
Community's access to attendance."""

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase
from .test_overtime import C1

MONDAY = D(2026, 3, 2)


@tagged("post_install", "-at_install")
class TestAccess(DoOvertimeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.attendance_user = new_test_user(
            cls.env,
            login="asistencia_usuario",
            name="Usuario de asistencia",
            groups="base.group_user,hr_attendance.group_hr_attendance_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def setUp(self):
        super().setUp()
        self.draft = self.sheet(self.eva, MONDAY, C1, approve=False)

    def test_a8_outsiders_read_no_sheet(self):
        """A8 (R90): an HR user, an accountant and an attendance user get
        an access error reading Eva's hours sheet of test C1 or its lines."""
        for user in (self.hr_user, self.accountant, self.attendance_user):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.draft.with_user(user).read(["worked_hours"])
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.draft.line_ids[:1].with_user(user).read(["start"])

    def test_a8_officer_reads_and_approves(self):
        """A8 (R90): the payroll officer reads and approves Eva's sheet of
        test C1."""
        sheet = self.draft.with_user(self.officer)
        self.assertEqual(sheet.worked_hours, 50.0)
        sheet.action_approve()
        self.assertEqual(sheet.state, "aprobada")
        self.assertEqual(sheet.approved_by_id, self.officer)

    def test_r90_attendance_users_keep_attendance(self):
        """R90: an attendance user still records and reads attendance."""
        Attendance = self.env["hr.attendance"].with_user(self.attendance_user)
        attendance = Attendance.create(
            {
                "employee_id": self.eva.id,
                "check_in": "2026-03-09 12:00:00",
                "check_out": "2026-03-09 16:00:00",
            }
        )
        self.assertEqual(attendance.worked_hours, 4.0)
