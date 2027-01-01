# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R30 of specs/l10n_do_payroll_statutory_pay.md: the Christmas salary
recomputed after December's payslip, the list of differences and the
complement (test B8; B12 for the complement accepted)."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoChristmasCase

DECEMBER_END = D(2026, 12, 31)


@tagged("post_install", "-at_install")
class TestChristmasDifferences(DoChristmasCase):
    def setUp(self):
        super().setUp()
        self.year_history(self.ana, 60000.0)
        self.paid = self.christmas(self.ana)
        self.paid.action_payslip_done()
        self.Difference = self.env["l10n_do.payroll.christmas.difference"]

    def differences(self):
        return self.Difference.search([("employee_id", "=", self.ana.id)])

    def test_b08_positive_difference(self):
        """B8 (R30): Ana's December 2026 regular payslip confirmed with DO_COM
        6,000.00 after B1: the list shows 60,500.00 recomputed against
        60,000.00 paid (N-W2); "Create complement" makes a complement payslip
        of 500.00, which is accepted (B12) and closes the difference."""
        self.assertFalse(self.differences(), "nothing before December's payslip")
        december = self.payslip(self.ana, 2026, 12, inputs={"DO_COM": 6000.0})
        december.action_payslip_done()
        line = self.differences()
        self.assertEqual(len(line), 1)
        self.assertEqual((line.year, line.payslip_id), (2026, self.paid))
        self.assertAlmostEqual(line.paid, 60000.00, places=2)
        self.assertAlmostEqual(line.recomputed, 60500.00, places=2)
        self.assertAlmostEqual(line.difference, 500.00, places=2)
        # N-W2 is in the language of whoever reads the list.
        self.assertEqual(
            line.with_context(lang="es_DO").message,
            "El salario de Navidad de Ana Ficticia Pérez para 2026 fue 60,000.00; "
            "con la nómina de diciembre resulta 60,500.00.",
        )
        self._officer_manages_ventas()
        line.with_user(self.officer).action_create_complement(pay_date=DECEMBER_END)
        complement = line.complement_id
        self.assertTrue(complement.l10n_do_christmas_complement)
        self.assertEqual(complement.l10n_do_christmas_origin_id, self.paid)
        self.assertEqual(complement.l10n_do_payslip_kind, "christmas")
        self.assertAmounts(complement, {"DO_NAV": 500.00, "DO_NETO": 500.00})
        self.assertFalse(self.messages(complement, "N-E1"))
        complement.action_payslip_done()
        self.assertEqual(complement.state, "done")
        self.assertFalse(self.differences(), "the difference is paid")

    def test_b08_complement_once(self):
        """R29, R30: a second complement of the same difference is refused,
        even confirmed without computing it again."""
        december = self.payslip(self.ana, 2026, 12, inputs={"DO_COM": 6000.0})
        december.action_payslip_done()
        line = self.differences()
        line.action_create_complement(pay_date=DECEMBER_END)
        first = line.complement_id
        second = self.env["hr.payslip"]._l10n_do_christmas_new(
            self.ana, 2026, DECEMBER_END, origin=self.paid
        )
        second.compute_sheet()
        self.assertAmounts(second, {"DO_NAV": 500.00})
        first.action_payslip_done()
        with self.assertRaises(UserError):
            second.with_context(without_compute_sheet=True).action_payslip_done()
        second.compute_sheet()
        self.assertAmounts(second, {"DO_NAV": 0.00, "DO_NETO": 0.00})

    def test_b08_negative_difference(self):
        """B8 (R30): with an unpaid leave in December instead (December paid
        50,000.00), the list shows 59,166.67 against 60,000.00 and offers no
        action: a negative difference is never deducted.

        December has 200 scheduled hours on the 44-hour week and D1 pays by
        hours: one sixth of them (33h20) unpaid leaves 50,000.00. Four whole
        days (32 hours) of the shipped unpaid leave, and 1h20 on Friday 18
        with a made-up unpaid leave taken by hours."""
        self.leave(self.ana, "leave_type_unpaid", D(2026, 12, 14), D(2026, 12, 17))
        self._hourly_unpaid_leave(self.ana, D(2026, 12, 18), 8.0, 8.0 + 4 / 3)
        december = self.payslip(self.ana, 2026, 12)
        self.assertAmounts(december, {"DO_SAL": 50000.00})
        december.action_payslip_done()
        line = self.differences()
        self.assertAlmostEqual(line.recomputed, 59166.67, places=2)
        self.assertAlmostEqual(line.paid, 60000.00, places=2)
        self.assertAlmostEqual(line.difference, -833.33, places=2)
        with self.assertRaises(UserError):
            line.action_create_complement()
        self.assertFalse(line.complement_id)

    def _hourly_unpaid_leave(self, employee, day, hour_from, hour_to):
        leave_type = self.env["hr.leave.type"].create(
            {
                "name": "Permiso sin sueldo por horas (prueba)",
                "l10n_do_work_entry_code": "DO_LV",
                "requires_allocation": False,
                "request_unit": "hour",
                "unpaid": True,
            }
        )
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Permiso de prueba",
                    "employee_id": employee.id,
                    "holiday_status_id": leave_type.id,
                    "request_date_from": day,
                    "request_date_to": day,
                    "request_hour_from": hour_from,
                    "request_hour_to": hour_to,
                }
            )
        )
        leave.action_approve()
        self.assertTrue(leave.request_unit_hours)
        self.assertEqual(leave.state, "validate")
        return leave

    def test_r30_no_difference(self):
        """R30: December paid as projected gives no line."""
        december = self.payslip(self.ana, 2026, 12)
        december.action_payslip_done()
        self.assertFalse(self.differences())
