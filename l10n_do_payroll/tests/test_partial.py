# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section H of specs/l10n_do_payroll.md: part of a month, salary changes and
leave (R61-R68), with the acceptance tests 18-24. Every amount is compared to
the cent."""

from datetime import timedelta

from odoo import Command
from odoo.tests import tagged

from .common import TZ, D
from .test_monthly import EXAMPLE_A, DoMonthlyCase


class DoPartialCase(DoMonthlyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The fixtures' schedule carries the 2026 public holidays (R5).
        cls.env["l10n_do.payroll.holiday.load"].create(
            {"year": 2026, "calendar_ids": [Command.set(cls.calendar.ids)]}
        ).action_load()
        cls.maria = cls._employee(
            "María Modelo Reyes", 60000.0, "99900000052", "199000080", cls.ventas
        )
        cls.part_time = cls.env["resource.calendar"].create(
            {
                "name": "Medio tiempo de prueba (20 horas)",
                "tz": TZ,
                "company_id": cls.company.id,
                "attendance_ids": [
                    Command.create(
                        {
                            "name": f"Día {day}",
                            "dayofweek": str(day),
                            "hour_from": 8.0,
                            "hour_to": 12.0,
                            "day_period": "morning",
                        }
                    )
                    for day in range(5)
                ],
            }
        )
        cls.pedro = cls._employee(
            "Pedro Parcial Soto",
            15000.0,
            "99900000060",
            "199000099",
            cls.ventas,
            calendar=cls.part_time,
        )

    def setUp(self):
        super().setUp()
        self._answers = {}

    def use(self, code, option):
        """Answer ``code`` with ``option``, replacing the answer in force: each
        new answer starts a day after the previous one, all before 2026."""
        count = self._answers[code] = self._answers.get(code, -1) + 1
        return self.answer(code, option, D(2025, 1, 1) + timedelta(days=count))

    def leave(self, employee, xmlid, start, end):
        """An approved leave of a shipped type (R64)."""
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Licencia de prueba",
                    "employee_id": employee.id,
                    "holiday_status_id": self.env.ref(f"l10n_do_payroll.{xmlid}").id,
                    "request_date_from": start,
                    "request_date_to": end,
                }
            )
        )
        leave.action_approve()
        self.assertEqual(leave.state, "validate")
        return leave

    def salary_lines(self, slip):
        return slip.line_ids.filtered(lambda line: line.code == "DO_SAL").sorted(
            lambda line: line.contract_id.date_version
        )


@tagged("post_install", "-at_install")
class TestPartOfMonth(DoPartialCase):
    """Acceptance tests 18-20 (R61, R62, R67)."""

    def test_18_hire(self):
        """Test 18 (R61, D1): Ana hired on 2026-03-16, March 2026 (192 scheduled
        hours, no holiday)."""
        self.ana.version_id.write(
            {"date_version": D(2026, 3, 16), "contract_date_start": D(2026, 3, 16)}
        )
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D1", self.compute_error(slip))
        for option, salary, net, extra in (
            ("horas", 32500.00, 30579.25, {"DO_SFS_PAT": 2304.25}),
            ("dias_2383", 32731.85, 30797.40, {}),
            ("dias_calendario", 30967.74, 29137.55, {}),
        ):
            with self.subTest(option=option):
                self.use("D1", option)
                slip.compute_sheet()
                self.assertAmounts(
                    slip,
                    dict(extra, DO_SAL=salary, DO_ISR=0.00, DO_NETO=net),
                )
                self.assertEqual(slip.l10n_do_decision_ids.option_code, option)

    def test_19_exit(self):
        """Test 19 (R61, R67, D1, D2): Ana leaves on 2026-06-12; the holiday of
        2026-06-04 is paid; the salary is below the minimum, so D2 is needed
        too."""
        self.ana.version_id.contract_date_end = D(2026, 6, 12)
        slip = self.new_payslip(self.ana, 2026, 6)
        message = self.compute_error(slip)
        self.assertIn("D1", message)
        self.use("D1", "horas")
        self.assertIn("D2", self.compute_error(slip))
        self.use("D2", "ninguno")
        for option, salary, net in (
            ("horas", 26250.00, 24698.62),
            ("dias_2383", 26437.26, 24874.82),
            ("dias_calendario", 24000.00, 22581.60),
        ):
            with self.subTest(option=option):
                if option != "horas":
                    self.use("D1", option)
                slip.compute_sheet()
                self.assertAmounts(slip, {"DO_SAL": salary, "DO_NETO": net})
        self.use("D1", "horas")
        self.use("D2", "proporcional")
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {"DO_SAL": 26250.00, "DO_BASE_TSS": 26250.00, "DO_NETO": 24698.62},
        )
        self.use("D2", "siempre")
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {
                "DO_SAL": 26250.00,
                "DO_SFS": 835.68,
                "DO_AFP": 788.95,
                "DO_NETO": 24625.37,
            },
        )
        self.assertEqual(slip.l10n_do_sfs_base, 27489.60)

    def test_19_proportional_minimum(self):
        """R67: with D2 = proporcional the minimum is reduced by the part of the
        month paid (84 of 192 hours): 12,026.70, below the salary."""
        self.ana.version_id.contract_date_end = D(2026, 6, 12)
        self.use("D1", "horas")
        self.use("D2", "proporcional")
        self.ana.version_id.wage = 20000.0
        slip = self.payslip(self.ana, 2026, 6)
        # 20,000.00 x 84 / 192 = 8,750.00, below 12,026.70: the base is raised.
        self.assertAmounts(slip, {"DO_SAL": 8750.00, "DO_BASE_TSS": 12026.70})

    def test_20_salary_change(self):
        """Test 20 (R62, D1): a second version from 2026-03-16 with a wage of
        66,000.00; one salary line per version, contributions and ISR on the
        month's total."""
        version = self.ana.create_version(
            {"date_version": D(2026, 3, 16), "wage": 66000.0}
        )
        self.assertEqual(version.schedule_pay, "monthly")
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D1", self.compute_error(slip))
        for option, parts, total, extra in (
            (
                "horas",
                [27500.00, 35750.00],
                63250.00,
                {
                    "DO_SFS": 1922.80,
                    "DO_AFP": 1815.28,
                    "DO_ISR": 4098.23,
                    "DO_NETO": 55413.69,
                },
            ),
            (
                "dias_2383",
                [27696.18, 36005.04],
                63701.22,
                {"DO_ISR": 4183.14, "DO_NETO": 55753.33},
            ),
            (
                "dias_calendario",
                [29032.26, 34064.52],
                63096.78,
                {"DO_ISR": 4069.40, "DO_NETO": 55298.36},
            ),
        ):
            with self.subTest(option=option):
                self.use("D1", option)
                slip.compute_sheet()
                lines = self.salary_lines(slip)
                self.assertEqual(
                    [round(line.total, 2) for line in lines], parts
                )
                self.assertEqual(
                    lines.contract_id, self.ana.version_ids, "one line per version"
                )
                self.assertAmounts(slip, dict(extra, DO_BRUTO=total))

    def test_r61_full_month_needs_no_d1(self):
        """R61, R21: a whole month on one version needs no D1."""
        slip = self.payslip(self.ana, 2026, 6)
        self.assertAmounts(slip, EXAMPLE_A)
        self.assertFalse(slip.l10n_do_decision_ids)


@tagged("post_install", "-at_install")
class TestLeave(DoPartialCase):
    """Acceptance tests 21-24 (R63-R68)."""

    def test_r64_leave_types(self):
        """R64: three leave types with their work-entry and TSS change codes,
        in Spanish; the worked days of a payslip carry the code."""
        expected = {
            "leave_type_unpaid": ("Licencia sin disfrute de sueldo", "DO_LV", "LV"),
            "leave_type_sick": ("Licencia médica", "DO_LD", "LD"),
            "leave_type_maternity": ("Licencia por maternidad", "DO_LM", "LM"),
        }
        for xmlid, values in expected.items():
            with self.subTest(xmlid=xmlid):
                leave_type = self.env.ref(f"l10n_do_payroll.{xmlid}").with_context(
                    lang="es_DO"
                )
                self.assertEqual(
                    (
                        leave_type.name,
                        leave_type.l10n_do_work_entry_code,
                        leave_type.l10n_do_tss_change_code,
                    ),
                    values,
                )
                self.assertFalse(leave_type.requires_allocation)
        self.leave(self.ana, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        slip = self.new_payslip(self.ana, 2026, 3)
        unpaid = slip.worked_days_line_ids.filtered(lambda w: w.code == "DO_LV")
        self.assertEqual(abs(unpaid.number_of_hours), 40.0)

    def test_21_unpaid_leave(self):
        """Test 21 (R63, D1): unpaid leave from 2026-03-09 to 2026-03-13."""
        self.leave(self.ana, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D1", self.compute_error(slip))
        for option, salary, isr, net in (
            ("horas", 47500.00, 1501.16, 43191.59),
            ("dias_2383", 47838.86, 1548.99, 43462.59),
            ("dias_calendario", 50322.58, 1899.53, 45448.98),
        ):
            with self.subTest(option=option):
                self.use("D1", option)
                slip.compute_sheet()
                self.assertAmounts(
                    slip, {"DO_SAL": salary, "DO_ISR": isr, "DO_NETO": net}
                )

    def test_22_sick_leave(self):
        """Test 22 (R65, D3): sick leave from 2026-03-09 to 2026-03-13 with D1
        = horas."""
        self.use("D1", "horas")
        self.leave(self.ana, "leave_type_sick", D(2026, 3, 9), D(2026, 3, 13))
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D3", self.compute_error(slip))
        self.use("D3", "nada")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_SAL": 47500.00, "DO_NETO": 43191.59})
        self.use("D3", "tres_dias")
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_SAL": 55000.00, "DO_ISR": 2559.68, "DO_NETO": 49189.82}
        )
        self.use("D3", "completo")
        slip.compute_sheet()
        self.assertAmounts(slip, EXAMPLE_A)

    def test_23_maternity_leave(self):
        """Test 23 (R66, R68, D4): María on maternity leave the whole of April
        2026, with D1 = horas."""
        self.use("D1", "horas")
        self.leave(self.maria, "leave_type_maternity", D(2026, 4, 1), D(2026, 4, 30))
        slip = self.new_payslip(self.maria, 2026, 4)
        self.assertIn("D4", self.compute_error(slip))
        self.use("D4", "mitad")
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {
                "DO_SAL": 0.00,
                "DO_SAL_LM": 30000.00,
                "DO_BASE_TSS": 30000.00,
                "DO_SFS": 912.00,
                "DO_AFP": 861.00,
                "DO_ISR": 0.00,
                "DO_NETO": 28227.00,
            },
        )
        half = slip.line_ids.filtered(lambda line: line.code == "DO_SAL_LM")
        self.assertEqual(
            half.salary_rule_id.with_context(lang="es_DO").name,
            "Salario durante licencia de maternidad (50 %)",
        )
        self.use("D4", "completo")
        slip.compute_sheet()
        self.assertAmounts(slip, EXAMPLE_A | {"DO_SAL_LM": None})
        self.use("D4", "nada")
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {
                "DO_SAL": 0.00,
                "DO_SAL_LM": None,
                "DO_BRUTO": 0.00,
                "DO_SFS": 0.00,
                "DO_AFP": 0.00,
                "DO_ISR": 0.00,
                "DO_NETO": 0.00,
                "DO_COSTO_PAT": 0.00,
            },
        )
        self.assertFalse(
            slip.l10n_do_decision_ids.filtered(lambda d: d.code == "D2"),
            "a zero TSS base needs no D2 (R67)",
        )
        # R68: it confirms and posts no entry.
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        self.assertFalse(slip.move_id)

    def test_24_part_time_minimum_base(self):
        """Test 24 (R67, D2): Pedro, 20 hours a week, wage 15,000.00, March
        2026."""
        self.assertEqual(self.pedro.version_id.l10n_do_weekly_hours(), 20)
        slip = self.new_payslip(self.pedro, 2026, 3)
        self.assertIn("D2", self.compute_error(slip))
        self.use("D2", "siempre")
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {
                "DO_SFS": 835.68,
                "DO_AFP": 788.95,
                "DO_NETO": 13375.37,
                "DO_SFS_PAT": 1949.01,
                "DO_AFP_PAT": 1951.76,
                "DO_SRL": 302.39,
                "DO_INFOTEP": 150.00,
            },
        )
        lower = {
            "DO_SFS": 456.00,
            "DO_AFP": 430.50,
            "DO_NETO": 14113.50,
            "DO_SFS_PAT": 1063.50,
            "DO_AFP_PAT": 1065.00,
            "DO_SRL": 165.00,
            "DO_INFOTEP": 150.00,
        }
        for option in ("proporcional", "ninguno"):
            with self.subTest(option=option):
                self.use("D2", option)
                slip.compute_sheet()
                self.assertAmounts(slip, lower)
                self.assertEqual(slip.l10n_do_sfs_base, 15000.0)
