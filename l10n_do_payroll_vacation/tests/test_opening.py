# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R52: the opening vacation balance, with acceptance test D9."""

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoVacationCase

NOTE = "Saldo al 31/12/2025 del registro anterior"


@tagged("post_install", "-at_install")
class TestOpeningBalance(DoVacationCase):
    def opening(self, user, employee, days, note=NOTE):
        wizard = (
            self.env["l10n_do.payroll.vacation.opening"]
            .with_user(user)
            .create(
                {
                    "employee_id": employee.id,
                    "number_of_days": days,
                    "date": D(2025, 12, 31),
                    "note": note,
                }
            )
        )
        action = wizard.action_create()
        return self.Allocation.browse(action["res_id"])

    def test_d9_opening_balance(self):
        """D9 (R52): a payroll manager creates for Bruno a "Saldo inicial"
        allocation of 5 days with its note: an approved allocation of
        "Vacaciones" with 5.00 days remaining. A second one is refused."""
        allocation = self.opening(self.manager, self.bruno, 5)
        self.assertEqual(allocation.holiday_status_id, self.vacation_type)
        self.assertEqual(
            (
                allocation.state,
                allocation.number_of_days,
                allocation.l10n_do_vacation_rule,
                allocation.l10n_do_vacation_note,
            ),
            ("validate", 5.0, "opening", NOTE),
        )
        self.assertEqual(self.bruno.l10n_do_vacation_balance(), 5)
        self.assertEqual(allocation.l10n_do_vacation_remaining, 5.0)
        with self.assertRaises(ValidationError):
            self.opening(self.manager, self.bruno, 2)

    def test_d9_note_required(self):
        """D9 (R52): an opening balance without a note is refused."""
        with self.assertRaises(ValidationError):
            self.allocate(
                self.bruno,
                5,
                D(2025, 12, 31),
                l10n_do_vacation_rule="opening",
                l10n_do_vacation_note="  ",
            )

    def test_r52_only_managers(self):
        """R52, R90: a payroll officer cannot record an opening balance."""
        with self.assertRaises(AccessError):
            self.opening(self.officer, self.bruno, 5)
        with self.assertRaises(AccessError):
            self.Allocation.with_user(self.officer).create(
                {
                    "holiday_status_id": self.vacation_type.id,
                    "employee_id": self.bruno.id,
                    "number_of_days": 5,
                    "date_from": D(2025, 12, 31),
                    "l10n_do_vacation_rule": "opening",
                    "l10n_do_vacation_note": NOTE,
                }
            )
