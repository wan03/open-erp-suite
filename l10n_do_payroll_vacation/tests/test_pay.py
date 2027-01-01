# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R54-R59: vacation pay, "Pagar vacaciones", the salary earned before the
vacation and the vacation days taken out of the regular payslips, with
acceptance tests D2 to D6. Money is compared to the cent."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.models.statutory import amount, format_rate
from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll.tests.statutory import collector

from .common import DoVacationCase

# D4: the off-cycle payslip of Tomás's vacation, dated 2026-07-17.
D4_OFFCYCLE = {
    "DO_SAL": 34800.00,
    "DO_VAC": 35249.69,
    "DO_SFS": 2129.51,
    "DO_AFP": 2010.43,
    "DO_ISR": 5377.80,
    "DO_NETO": 60531.95,
}
D4_JULY = {
    "DO_SAL": 34800.00,
    "DO_SAL_ADEL": -34800.00,
    "DO_VAC": None,
    "DO_SFS": 0.00,
    "DO_AFP": 0.00,
    "DO_ISR": 0.00,
    "DO_NETO": 0.00,
}


@tagged("post_install", "-at_install")
class TestVacationPay(DoVacationCase):
    def tomas_vacation(self, end=None):
        return self.vacation(self.tomas, D(2026, 7, 20), end or D(2026, 8, 5))

    def test_d2_daily_rate(self):
        """D2 (R5, R54): 60,000.00 ÷ 23.83 = 2,517.834662: Tomás 14 days
        35,249.69; Ana 18 days 45,321.02; 8 days 20,142.68."""
        rate = self.tomas.l10n_do_vacation_daily_rate(D(2026, 7, 19))
        self.assertEqual(format_rate(rate), "2,517.834662")
        self.assertEqual(float(amount(14, rate)), 35249.69)
        ana = self.ana.l10n_do_vacation_daily_rate(D(2026, 7, 19))
        self.assertEqual(float(amount(18, ana)), 45321.02)
        self.assertEqual(float(amount(8, ana)), 20142.68)

    def test_d3_raise_before_the_vacation(self):
        """D3 (R54): Rosa's 14 days from 2026-08-03, wage 66,000.00 since
        2026-07-01: 38,774.65, on the payslip that pays it."""
        self.use("D18", "medio_dia")
        end = self.rosa.l10n_do_vacation_end_date(D(2026, 8, 3), 14)
        leave = self.vacation(self.rosa, D(2026, 8, 3), end)
        self.assertEqual(leave.number_of_days, 14.0)
        slip = self.pay(leave, D(2026, 7, 31))
        self.assertAmounts(slip, {"DO_VAC": 38774.65})
        self.assertEqual(leave.l10n_do_vacation_amount, 38774.65)
        self.assertEqual(format_rate(leave.l10n_do_vacation_daily_rate), "2,769.618128")

    def test_d4_offcycle_medio_dia(self):
        """D4 (R9, R53, R55-R57, R59, D18 medio_dia): "Pagar vacaciones" with an
        off-cycle payslip dated 2026-07-17 pays the salary of 1 to 19 July
        (116 of 200 hours) and DO_VAC; July's regular payslip pays its salary
        and DO_SAL_ADEL, withholds nothing, net 0.00; August's pays 160 of 188
        hours."""
        self.use("D18", "medio_dia")
        leave = self.tomas_vacation()
        off = self.pay(leave, D(2026, 7, 17))
        self.assertEqual(
            (
                off.l10n_do_payslip_kind,
                off.l10n_do_pay_date,
                off.l10n_do_advance_date_from,
                off.l10n_do_advance_date_to,
            ),
            ("vacation", D(2026, 7, 17), D(2026, 7, 1), D(2026, 7, 19)),
        )
        self.assertAmounts(off, D4_OFFCYCLE)
        self.assertFalse(self.warnings(off, "V-W1"))
        off.action_payslip_done()
        self.assertTrue(leave.l10n_do_vacation_paid)
        self.assertEqual(leave.l10n_do_vacation_days_paid, 14.0)
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(july, D4_JULY)
        self.assertFalse(self.warnings(july, "V-W1"))
        july.action_payslip_done()
        august = self.payslip(self.tomas, 2026, 8)
        self.assertAmounts(
            august,
            {
                "DO_SAL": 51063.83,
                "DO_SFS": 1552.34,
                "DO_AFP": 1465.53,
                "DO_ISR": 2004.14,
                "DO_NETO": 46041.82,
            },
        )

    def test_d4_dia_completo(self):
        """D4 (R57, D18 dia_completo): the vacation ends on 2026-08-04;
        August's regular payslip pays 168 of 188 hours."""
        self.use("D18", "dia_completo")
        leave = self.tomas_vacation(D(2026, 8, 4))
        self.assertEqual(leave.number_of_days, 14.0)
        off = self.pay(leave, D(2026, 7, 17))
        self.assertAmounts(off, D4_OFFCYCLE)
        off.action_payslip_done()
        self.assertAmounts(
            self.payslip(self.tomas, 2026, 8),
            {
                "DO_SAL": 53617.02,
                "DO_SFS": 1629.96,
                "DO_AFP": 1538.81,
                "DO_ISR": 2364.49,
                "DO_NETO": 48083.76,
            },
        )

    def test_d4_d7_no(self):
        """D4 (R59, D7 no): the off-cycle payslip has SFS 1,057.92, AFP 998.76,
        ISR 5,794.45, net 62,198.56."""
        self.use("D18", "medio_dia")
        self.use("D7", "no")
        self.assertAmounts(
            self.pay(self.tomas_vacation(), D(2026, 7, 17)),
            {
                "DO_SFS": 1057.92,
                "DO_AFP": 998.76,
                "DO_ISR": 5794.45,
                "DO_NETO": 62198.56,
            },
        )

    def test_d5_on_the_june_payslip(self):
        """D5 (R55): the same vacation paid on Tomás's June regular payslip:
        June SFS 2,895.59, AFP 2,733.67, ISR 10,988.05, net 78,632.38; July's
        regular payslip pays 34,800.00, SFS 1,057.92, AFP 998.76, ISR 0.00, net
        32,743.32; no V-W1. Paying the vacation a second time is refused."""
        self.use("D18", "medio_dia")
        leave = self.tomas_vacation()
        june = self.payslip(self.tomas, 2026, 6, compute=False)
        self.assertEqual(self.pay(leave, payslip=june), june)
        self.assertAmounts(
            june,
            {
                "DO_SAL": 60000.00,
                "DO_VAC": 35249.69,
                "DO_SFS": 2895.59,
                "DO_AFP": 2733.67,
                "DO_ISR": 10988.05,
                "DO_NETO": 78632.38,
            },
        )
        self.assertFalse(self.warnings(june, "V-W1"))
        june.action_payslip_done()
        with self.assertRaises(UserError):
            self.pay(leave, D(2026, 7, 17))
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(
            july,
            {
                "DO_SAL": 34800.00,
                "DO_SAL_ADEL": None,
                "DO_SFS": 1057.92,
                "DO_AFP": 998.76,
                "DO_ISR": 0.00,
                "DO_NETO": 32743.32,
            },
        )
        self.assertFalse(self.warnings(july, "V-W1"))

    def test_d5_paid_late(self):
        """D5 (R55): paying with an off-cycle payslip dated 2026-07-20, the
        first day of the vacation, warns V-W1; it can still be confirmed."""
        self.use("D18", "medio_dia")
        off = self.pay(self.tomas_vacation(), D(2026, 7, 20))
        warning = self.warnings(off, "V-W1")
        self.assertEqual(warning.severity, "warning")
        self.assertIn("20/07/2026", warning.message)
        off.action_payslip_done()
        self.assertEqual(off.state, "done")

    def test_r55_unpaid_vacation_warns_on_the_regular_payslip(self):
        """R55, R57: July's regular payslip takes the days of an approved
        vacation nobody paid out of the pay and warns V-W1."""
        self.use("D18", "medio_dia")
        self.tomas_vacation()
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(july, {"DO_SAL": 34800.00, "DO_VAC": None})
        self.assertTrue(self.warnings(july, "V-W1"))

    def test_r55_only_approved_vacations(self):
        """R55: only an approved vacation is paid, and only a vacation."""
        self.use("D18", "medio_dia")
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5), approve=False)
        with self.assertRaises(UserError):
            self.pay(leave, D(2026, 7, 17))

    def test_r55_regular_payslip_before_the_vacation(self):
        """R55: a regular payslip pays a vacation only when its period ends
        before the vacation starts."""
        self.use("D18", "medio_dia")
        leave = self.tomas_vacation()
        july = self.payslip(self.tomas, 2026, 7, compute=False)
        with self.assertRaises(UserError):
            self.pay(leave, payslip=july)

    def test_d6_variable_pay(self):
        """D6 (R58, D19): Carmen, with commissions in the 12 months before her
        vacation of 14 days from 2026-07-06 (history July 2025 to June 2026:
        360,000.00; June 2026 33,000.00): the daily rate stops naming D19;
        salario_fijo 14,687.37, ultimo_mes 19,387.33, promedio_12_meses
        17,624.84."""
        for month in range(7, 13):
            self.history(self.carmen, (2025, month), (2025, month), 30000.0)
        self.history(self.carmen, (2026, 1), (2026, 1), 30000.0)
        self.history(self.carmen, (2026, 2), (2026, 5), 29250.0)
        self.history(self.carmen, (2026, 6), (2026, 6), 33000.0)
        reference = D(2026, 7, 5)
        with self.assertRaises(UserError) as error:
            self.carmen.l10n_do_vacation_daily_rate(reference)
        self.assertIn("D19", str(error.exception))
        for option, expected in (
            ("salario_fijo", 14687.37),
            ("ultimo_mes", 19387.33),
            ("promedio_12_meses", 17624.84),
        ):
            with self.subTest(option=option):
                self.use("D19", option)
                found = collector()
                rate = self.carmen.l10n_do_vacation_daily_rate(reference, found)
                self.assertFalse(found.errors)
                self.assertEqual(float(amount(14, rate)), expected)
                self.assertIn("D19", found.decisions)

    def test_r58_no_variable_pay_no_d19(self):
        """R58: Tomás, with only his wage, needs no D19."""
        self.payslip(self.tomas, 2026, 5).action_payslip_done()
        found = collector()
        self.tomas.l10n_do_vacation_daily_rate(D(2026, 7, 19), found)
        self.assertNotIn("D19", found.decisions)
        self.assertFalse(found.missing_decisions)

    def test_r57_other_leave_types(self):
        """Issue #344, R57: a Community leave type without a Dominican code
        takes nothing from the regular pay; unpaid leave still does."""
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
                    "request_date_to": D(2026, 7, 24),
                }
            )
        )
        leave.action_approve()
        self.assertEqual(leave.state, "validate")
        self.assertAmounts(self.payslip(self.tomas, 2026, 7), {"DO_SAL": 60000.00})
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 8, 3), D(2026, 8, 7))
        self.assertAmounts(
            self.payslip(self.tomas, 2026, 8), {"DO_SAL": 60000.00 * 148 / 188}
        )

    def test_r57_holiday_inside_the_vacation(self):
        """R53, R57: a public holiday inside a vacation is paid by the regular
        payslip as paid rest: Thursday 2026-06-04 stays in June's pay."""
        self.use("D18", "medio_dia")
        leave = self.vacation(self.tomas, D(2026, 6, 1), D(2026, 6, 5))
        self.assertEqual(leave.number_of_days, 4.0)
        self.pay(leave, D(2026, 5, 29)).action_payslip_done()
        june = self.payslip(self.tomas, 2026, 6)
        hours = june.sudo()._l10n_do_period_vacations()
        self.assertEqual(hours, leave)
        # June 2026: 1 to 5 June take 32 of the month's scheduled hours, the
        # holiday's 8 stay paid.
        total = sum(
            8 if day.weekday() < 5 else 4 if day.weekday() == 5 else 0
            for day in (D(2026, 6, n) for n in range(1, 31))
        )
        self.assertAmounts(june, {"DO_SAL": round(60000.0 * (total - 32) / total, 2)})
