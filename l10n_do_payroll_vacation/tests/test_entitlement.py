# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R51: the vacation earned on each anniversary, with acceptance test D1."""

from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoVacationCase


@tagged("post_install", "-at_install")
class TestEntitlement(DoVacationCase):
    def allocations(self, employee):
        return self.Allocation.search(
            [
                ("employee_id", "=", employee.id),
                ("holiday_status_id", "=", self.vacation_type.id),
            ],
            order="date_from, id",
        )

    def test_d1_anniversaries(self):
        """D1 (R51): the job for 2026-01-01 gives Tomás 14 days for his service
        year 2025; for 2026-01-04, Ana 18 days (her 5th anniversary). The
        allocations are approved, have no end and record the service year and
        the rule. Running the job twice creates nothing more."""
        Employee = self.Employee
        Employee.l10n_do_create_vacation_allocations(D(2026, 1, 1))
        tomas = self.allocations(self.tomas)
        self.assertEqual(len(tomas), 1)
        self.assertEqual(
            (
                tomas.number_of_days,
                tomas.state,
                tomas.date_from,
                tomas.date_to,
                tomas.l10n_do_vacation_rule,
                tomas.l10n_do_service_year,
                tomas.l10n_do_service_year_start,
                tomas.l10n_do_service_year_end,
            ),
            (
                14.0,
                "validate",
                D(2026, 1, 1),
                False,
                "14",
                1,
                D(2025, 1, 1),
                D(2025, 12, 31),
            ),
        )
        self.assertFalse(self.allocations(self.ana), "Ana's anniversary is 4 January")
        Employee.l10n_do_create_vacation_allocations(D(2026, 1, 4))
        ana = self.allocations(self.ana)
        self.assertEqual(
            (
                ana.number_of_days,
                ana.l10n_do_vacation_rule,
                ana.l10n_do_service_year,
                ana.l10n_do_service_year_start,
                ana.l10n_do_service_year_end,
            ),
            (18.0, "18", 5, D(2025, 1, 4), D(2026, 1, 3)),
        )
        count = self.Allocation.search_count([])
        self.assertFalse(Employee.l10n_do_create_vacation_allocations(D(2026, 1, 1)))
        self.assertFalse(Employee.l10n_do_create_vacation_allocations(D(2026, 1, 4)))
        self.assertEqual(self.Allocation.search_count([]), count)

    def test_d1_unpaid_leave_changes_nothing(self):
        """D1 (R51, R11): Tomás with unpaid leave from 9 to 13 March 2026 still
        gets 14 days on 2027-01-01, for his second service year."""
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        self.Employee.l10n_do_create_vacation_allocations(D(2027, 1, 1))
        allocation = self.allocations(self.tomas)
        self.assertEqual(
            (
                allocation.number_of_days,
                allocation.l10n_do_service_year,
                allocation.l10n_do_service_year_start,
            ),
            (14.0, 2, D(2026, 1, 1)),
        )

    def test_r51_fourth_and_fifth_anniversaries(self):
        """R51: 14 days at anniversaries 1 to 4, 18 from the 5th."""
        employee = self._employee(
            "Rita Aniversario Paz", 50000.0, "99900000235", start=D(2022, 3, 2)
        )
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 3, 2))
        self.Employee.l10n_do_create_vacation_allocations(D(2027, 3, 2))
        self.assertEqual(
            [
                (a.l10n_do_service_year, a.number_of_days)
                for a in self.allocations(employee)
            ],
            [(4, 14.0), (5, 18.0)],
        )

    def test_r51_leap_day_and_not_yet_a_year(self):
        """R3, R51: a start on 29 February has its anniversary on 28 February;
        an employee with less than a year gets nothing; a day that is not an
        anniversary gives nothing."""
        employee = self._employee(
            "Lía Bisiesto Mora", 50000.0, "99900000243", start=D(2024, 2, 29)
        )
        self.Employee.l10n_do_create_vacation_allocations(D(2025, 2, 27))
        self.assertFalse(self.allocations(employee))
        self.Employee.l10n_do_create_vacation_allocations(D(2025, 2, 28))
        self.assertEqual(
            self.allocations(employee).l10n_do_service_year_end, D(2025, 2, 27)
        )
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 7, 16))
        self.assertFalse(self.allocations(self.luis), "Luis started on 2026-07-16")

    def test_r51_ended_contract(self):
        """R51: an employee whose contract ended before the anniversary gets
        nothing."""
        self.leaves_on(self.tomas, D(2025, 12, 15))
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 1, 1))
        self.assertFalse(self.allocations(self.tomas))

    def test_r51_late_run(self):
        """R51: the daily job run late creates the allocations of the days it
        missed, as runs on time would have."""
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_do_payroll_vacation.entitlement_last_day", "2026-01-02"
        )
        with freeze_time("2026-01-05 12:00:00"):
            self.Employee._cron_l10n_do_vacation_entitlement()
        self.assertEqual(self.allocations(self.ana).number_of_days, 18.0)
        self.assertEqual(
            self.env["ir.config_parameter"].sudo().get_param(
                "l10n_do_payroll_vacation.entitlement_last_day"
            ),
            "2026-01-05",
        )
