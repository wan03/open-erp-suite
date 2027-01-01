# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R60: pending vacations (V-W2), a short first vacation (V-W3) and a minor's
split vacation (V-W4), with acceptance test D7. Warnings never block."""

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoVacationCase


@tagged("post_install", "-at_install")
class TestVacationChecks(DoVacationCase):
    def test_d7_pending(self):
        """D7 (R60 a): on 2026-07-05 Ana's 18 days acquired on 2026-01-04 are
        untaken: listed under "Vacaciones pendientes" with V-W2; on 2026-07-04
        they are not six months old yet."""
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 1, 4))
        allocation = self.Allocation.search([("employee_id", "=", self.ana.id)])
        Allocation = self.es(self.Allocation)
        pending = Allocation.l10n_do_pending_vacations(D(2026, 7, 5))
        self.assertEqual(pending, {allocation: 18})
        self.assertFalse(Allocation.l10n_do_pending_vacations(D(2026, 7, 4)))
        listed = Allocation.with_context(l10n_do_date=D(2026, 7, 5)).search(
            [("l10n_do_vacation_pending", "=", True)]
        )
        self.assertEqual(listed, allocation)
        self.assertEqual(listed.l10n_do_vacation_remaining, 18.0)
        self.assertEqual(
            listed.l10n_do_vacation_pending_message,
            "V-W2: Ana Ficticia Pérez tiene 18 días de vacaciones adquiridos el "
            "04/01/2026 sin disfrutar después de seis meses (CT art. 188).",
        )
        action = self.env.ref("l10n_do_payroll_vacation.action_pending_vacations")
        self.assertIn("l10n_do_vacation_pending", action.domain)

    def test_r60_pending_partly_taken(self):
        """R60 (a): vacations take the oldest days first; an allocation fully
        taken is not pending, the next one is for the days left."""
        self.use("D18", "medio_dia")
        old = self.allocate(self.tomas, 5, D(2025, 6, 1))
        new = self.allocate(self.tomas, 14, D(2026, 1, 1))
        self.vacation(self.tomas, D(2026, 3, 2), D(2026, 3, 11))
        pending = self.Allocation.l10n_do_pending_vacations(D(2026, 7, 5))
        self.assertNotIn(old, pending)
        self.assertEqual(pending[new], 14 + 5 - 8.5)

    def test_d7_short_first_vacation(self):
        """D7 (R60 b): a first vacation of 3 days in a service year warns V-W3;
        a later one of the same year does not; a first one of a week does
        not. The warning does not block approval."""
        self.use("D18", "medio_dia")
        first = self.es(self.vacation(self.ana, D(2026, 3, 2), D(2026, 3, 4)))
        self.assertEqual(first.state, "validate")
        self.assertIn(
            "V-W3: El primer período de vacaciones del año de servicio dura menos de "
            "una semana (CT art. 177).",
            first.l10n_do_vacation_warnings,
        )
        second = self.vacation(self.ana, D(2026, 3, 9), D(2026, 3, 11))
        self.assertNotIn("V-W3", second.l10n_do_vacation_warnings or "")
        week = self.vacation(self.tomas, D(2026, 3, 2), D(2026, 3, 8), days=14)
        self.assertNotIn("V-W3", week.l10n_do_vacation_warnings or "")

    def test_d7_minor_splits(self):
        """D7 (R60 c): an employee aged 17 taking 7 of 14 days warns V-W4;
        taking the 14 days does not (D18 dia_completo)."""
        self.use("D18", "dia_completo")
        minor = self._employee(
            "Joven Prueba Sosa", 30000.0, "99900000250", birthday=D(2009, 3, 1)
        )
        self.allocate(minor, 14, D(2026, 1, 1))
        part = self.es(self.vacation(minor, D(2026, 3, 2), D(2026, 3, 9)))
        self.assertEqual(part.number_of_days, 7.0)
        self.assertIn(
            "V-W4: Joven Prueba Sosa es menor de edad y sus vacaciones no se pueden "
            "fraccionar (CT art. 177).",
            part.l10n_do_vacation_warnings,
        )
        part.action_refuse()
        whole = self.vacation(minor, D(2026, 3, 2), D(2026, 3, 17))
        self.assertEqual(whole.number_of_days, 14.0)
        self.assertNotIn("V-W4", whole.l10n_do_vacation_warnings or "")
