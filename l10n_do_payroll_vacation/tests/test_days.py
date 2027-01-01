# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R53 and decision D18: vacation days are working days; Sundays and public
holidays never count; a short Saturday counts as D18 says. Other leave types
keep Community's count."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoVacationCase

JULY, AUGUST = D(2026, 7, 1), D(2026, 8, 1)


@tagged("post_install", "-at_install")
class TestVacationDays(DoVacationCase):
    def test_d4_medio_dia(self):
        """D4 (R53, D18 medio_dia): 14 days from Monday 2026-07-20 end on
        Wednesday 2026-08-05: 10.5 days in July, 3.5 in August."""
        self.use("D18", "medio_dia")
        self.assertEqual(
            self.tomas.l10n_do_vacation_end_date(D(2026, 7, 20), 14), D(2026, 8, 5)
        )
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.assertEqual(leave.number_of_days, 14.0)
        self.assertEqual(
            leave.l10n_do_vacation_days_by_month(), {JULY: 10.5, AUGUST: 3.5}
        )

    def test_d4_dia_completo(self):
        """D4 (R53, D18 dia_completo): the same 14 days end on Tuesday
        2026-08-04: 11 days in July, 3 in August."""
        self.use("D18", "dia_completo")
        self.assertEqual(
            self.tomas.l10n_do_vacation_end_date(D(2026, 7, 20), 14), D(2026, 8, 4)
        )
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 4))
        self.assertEqual(leave.number_of_days, 14.0)
        self.assertEqual(leave.l10n_do_vacation_days_by_month(), {JULY: 11, AUGUST: 3})
        self.assertEqual(leave.number_of_hours, 104.0)

    def test_d18_needed_only_with_a_short_saturday(self):
        """R53, R10: a vacation that includes a Saturday waits for D18 (D-E4,
        naming it); Monday to Friday needs no answer."""
        with self.assertRaises(UserError) as error:
            self.vacation(self.tomas, D(2026, 7, 20), D(2026, 7, 25))
        self.assertIn("D18", str(error.exception))
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 7, 24))
        self.assertEqual(leave.number_of_days, 5.0)

    def test_r53_holidays_and_sundays(self):
        """R53: a public holiday (Thursday 2026-06-04) and Sundays are never
        vacation days."""
        self.use("D18", "medio_dia")
        leave = self.vacation(self.tomas, D(2026, 6, 1), D(2026, 6, 7))
        self.assertEqual(leave.number_of_days, 4.5)
        self.assertEqual(
            self.tomas.l10n_do_vacation_end_date(D(2026, 6, 1), 5), D(2026, 6, 8)
        )

    def test_other_leave_types_keep_community(self):
        """Issue #344: a leave type of Community counts as Community does,
        without D18, and stays out of the vacation rules."""
        other = self.env["hr.leave.type"].create(
            {
                "name": "Permiso de prueba",
                "requires_allocation": False,
                "request_unit": "day",
                "company_id": self.company.id,
            }
        )
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Permiso",
                    "employee_id": self.tomas.id,
                    "holiday_status_id": other.id,
                    "request_date_from": D(2026, 7, 20),
                    "request_date_to": D(2026, 7, 25),
                }
            )
        )
        self.assertEqual(leave.number_of_days, 6.0, "Community counts the Saturday")
        self.assertFalse(leave.l10n_do_vacation_warnings)
        self.assertFalse(other.l10n_do_vacation)
