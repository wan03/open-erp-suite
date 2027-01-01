# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section G of specs/l10n_do_payroll.md: fortnightly pay (R56-R60), with the
acceptance tests 14-17, and R59 checked line by line against the monthly
payslip for the worked examples and for a hire, an exit and a salary change
in either fortnight, with both answers to D10."""

import calendar

from odoo import Command
from odoo.tests import tagged

from .common import D
from .test_monthly import EXAMPLE_A
from .test_partial import DoPartialCase

D_E5 = "Las nóminas quincenales van del 1 al 15 y del 16 al último día del mes."


class DoFortnightCase(DoPartialCase):
    def setUp(self):
        super().setUp()
        # The sums are checked several times on the same month (R77).
        self.env["ir.config_parameter"].sudo().set_param(
            "payroll.allow_cancel_payslips", True
        )

    def structure(self, employee, kind):
        """Put every version of ``employee`` on the company's structure of
        ``kind`` with its pay schedule (R56)."""
        employee.version_ids.write(
            {
                "struct_id": self.company.l10n_do_payroll_structure(kind).id,
                "schedule_pay": "monthly" if kind == "monthly" else "bi-monthly",
            }
        )

    def fortnight(self, employee, year, month, half, inputs=None, compute=True):
        """The first (1) or second (2) fortnightly payslip of the month; None
        when the employee has no version in the first fortnight."""
        last = calendar.monthrange(year, month)[1]
        start, end = (
            (D(year, month, 1), D(year, month, 15))
            if half == 1
            else (D(year, month, 16), D(year, month, last))
        )
        contract = None
        versions = employee.version_ids.filtered(
            lambda v: v.date_start <= end and (not v.date_end or v.date_end >= start)
        )
        if not versions:
            if half == 1:
                return None
            # R59: an exit in the first fortnight still has its second one.
            contract = employee.version_ids.sorted("date_version")[-1]
        return self.payslip_for(
            employee, start, end, inputs, compute=compute, contract=contract
        )

    @staticmethod
    def totals(*slips):
        """Line totals by code, and the salary by version, summed over the
        payslips."""
        totals = {}
        for slip in slips:
            for line in slip.line_ids if slip else []:
                keys = [line.code]
                if line.code == "DO_SAL":
                    keys.append((line.code, line.contract_id.id))
                for key in keys:
                    totals[key] = round(totals.get(key, 0.0) + line.total, 2)
        return totals

    def assertSumsToMonth(
        self, employee, year, month, first_inputs=None, second_inputs=None
    ):
        """R59: the two fortnights of the month add up, line by line, to the
        monthly payslip for the same data, with both answers to D10."""
        inputs = dict(first_inputs or {})
        for code, amount in (second_inputs or {}).items():
            inputs[code] = inputs.get(code, 0.0) + amount
        # Confirming the first fortnight must not stop at the minimum wage
        # check (R71): some examples are paid below it on purpose.
        employee.version_ids.l10n_do_min_wage_exception = "Excepción de prueba"
        self.structure(employee, "monthly")
        monthly = self.payslip(employee, year, month, inputs=inputs)
        expected = self.totals(monthly)
        self.structure(employee, "fortnightly")
        for option in ("proporcional", "segunda_quincena"):
            with self.subTest(employee=employee.name, month=month, d10=option):
                self.use("D10", option)
                first = self.fortnight(employee, year, month, 1, first_inputs)
                if first:
                    first.action_payslip_done()
                second = self.fortnight(employee, year, month, 2, second_inputs)
                got = self.totals(first, second)
                for key in set(expected) | set(got):
                    self.assertAlmostEqual(
                        got.get(key, 0.0),
                        expected.get(key, 0.0),
                        places=2,
                        msg=f"{key}: fortnights {got.get(key)} month "
                        f"{expected.get(key)}",
                    )
                (second | (first or second)).action_payslip_cancel()
        self.structure(employee, "monthly")
        monthly.action_payslip_cancel()
        return expected


@tagged("post_install", "-at_install")
class TestFortnightly(DoFortnightCase):
    """Acceptance tests 14-17 (R56-R60, D10). Ana's version uses the
    fortnightly structure and the pay schedule twice a month from
    2026-01-01."""

    def setUp(self):
        super().setUp()
        self.ana.create_version(
            {
                "date_version": D(2026, 1, 1),
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )

    def test_r6_fortnightly_structure(self):
        """R6, R56: the fortnightly structure, per company, with the pay items
        of the monthly one, in Spanish."""
        structure = self.company.l10n_do_payroll_structure("fortnightly")
        template = self.env.ref("l10n_do_payroll.structure_fortnightly")
        self.assertNotEqual(structure, template)
        self.assertEqual(structure.l10n_do_kind, "fortnightly")
        self.assertEqual(
            template.with_context(lang="es_DO").name, "Nómina quincenal RD"
        )
        self.assertEqual(
            structure.rule_ids,
            self.env.ref("l10n_do_payroll.structure_monthly").rule_ids,
        )

    def test_14_proportional(self):
        """Test 14 (R57, R59, D10): proporcional, March 2026."""
        first = self.fortnight(self.ana, 2026, 3, 1, compute=False)
        self.assertIn("D10", self.compute_error(first))
        self.use("D10", "proporcional")
        first.compute_sheet()
        self.assertAmounts(
            first,
            {
                "DO_SAL": 30000.00,
                "DO_SFS": 912.00,
                "DO_AFP": 861.00,
                "DO_ISR": 1743.33,
                "DO_NETO": 26483.67,
                "DO_SFS_PAT": 2127.00,
                "DO_AFP_PAT": 2130.00,
                "DO_SRL": 330.00,
                "DO_INFOTEP": 300.00,
            },
        )
        first.action_payslip_done()
        second = self.fortnight(self.ana, 2026, 3, 2)
        self.assertAmounts(
            second,
            {
                "DO_SAL": 30000.00,
                "DO_SFS": 912.00,
                "DO_AFP": 861.00,
                "DO_ISR": 1743.32,
                "DO_NETO": 26483.68,
            },
        )
        totals = self.totals(first, second)
        for code, amount in EXAMPLE_A.items():
            with self.subTest(code=code):
                self.assertAlmostEqual(totals.get(code, 0.0), amount or 0.0, places=2)
        self.assertEqual(first.l10n_do_decision_ids.code, "D10")

    def test_15_second_fortnight(self):
        """Test 15 (R58, R59): segunda_quincena: the first fortnight pays its
        salary with no deduction, the second withholds the whole month."""
        self.use("D10", "segunda_quincena")
        first = self.fortnight(self.ana, 2026, 3, 1)
        self.assertAmounts(
            first,
            {
                "DO_SAL": 30000.00,
                "DO_SFS": 0.00,
                "DO_AFP": 0.00,
                "DO_ISR": 0.00,
                "DO_SFS_PAT": 0.00,
                "DO_COSTO_PAT": 0.00,
                "DO_NETO": 30000.00,
            },
        )
        first.action_payslip_done()
        second = self.fortnight(self.ana, 2026, 3, 2)
        self.assertAmounts(
            second,
            {
                "DO_SFS": 1824.00,
                "DO_AFP": 1722.00,
                "DO_ISR": 3486.65,
                "DO_NETO": 22967.35,
                "DO_SFS_PAT": 4254.00,
            },
        )

    def test_16_commission_in_first_fortnight(self):
        """Test 16 (R57, R59): a commission of 10,000.00 in the first
        fortnight."""
        self.use("D10", "proporcional")
        first = self.fortnight(self.ana, 2026, 3, 1, {"DO_COM": 10000.0})
        self.assertAmounts(
            first, {"DO_SFS": 1216.00, "DO_AFP": 1148.00, "DO_ISR": 3700.47}
        )
        first.action_payslip_done()
        second = self.fortnight(self.ana, 2026, 3, 2)
        self.assertAmounts(
            second, {"DO_SFS": 912.00, "DO_AFP": 861.00, "DO_ISR": 1667.98}
        )
        totals = self.totals(first, second)
        self.assertEqual(
            (totals["DO_SFS"], totals["DO_AFP"], totals["DO_ISR"]),
            (2128.00, 2009.00, 5368.45),
        )

    def test_17_periods_and_order(self):
        """Test 17 (R56, R60): a fortnightly payslip from the 1st to the 20th is
        refused (D-E5); the second fortnight is not computed while the first is
        in draft, nor while it is computed but not confirmed: the second
        subtracts what the first paid and withheld (R57)."""
        self.use("D10", "proporcional")
        slip = self.payslip_for(self.ana, D(2026, 3, 1), D(2026, 3, 20), compute=False)
        self.assertEqual(self.compute_error(slip), D_E5)
        first = self.fortnight(self.ana, 2026, 3, 1, compute=False)
        first.number = "QUINCENA/001"
        second = self.fortnight(self.ana, 2026, 3, 2, compute=False)
        message = self.compute_error(second)
        self.assertIn("QUINCENA/001", message)
        self.assertIn("borrador", message)
        first.compute_sheet()
        self.assertIn("QUINCENA/001", self.compute_error(second))
        first.action_payslip_done()
        second.compute_sheet()
        self.assertAmounts(second, {"DO_SAL": 30000.00})

    def test_r56_schedules(self):
        """R56: each structure refuses the other's pay schedule, and both refuse
        other schedules."""
        self.use("D10", "proporcional")
        version = self.ana.version_id
        version.schedule_pay = "monthly"
        self.compute_error(self.fortnight(self.ana, 2026, 3, 1, compute=False))
        for schedule in ("bi-weekly", "weekly"):
            version.schedule_pay = schedule
            with self.subTest(schedule=schedule):
                self.compute_error(self.fortnight(self.ana, 2026, 3, 1, compute=False))
        version.write(
            {
                "schedule_pay": "bi-monthly",
                "struct_id": self.company.l10n_do_payroll_structure("monthly").id,
            }
        )
        self.compute_error(self.payslip(self.ana, 2026, 3, compute=False))

    def test_r60_hired_in_second_fortnight(self):
        """R60: hired on the 16th or later, the second fortnight is the whole
        month (prorated as D1 says)."""
        self.use("D10", "proporcional")
        self.use("D1", "horas")
        self.ana.version_ids.filtered(
            lambda v: v.date_version == D(2026, 1, 1)
        ).unlink()
        self.structure(self.ana, "fortnightly")
        self.ana.version_id.write(
            {"date_version": D(2026, 3, 16), "contract_date_start": D(2026, 3, 16)}
        )
        self.assertIsNone(self.fortnight(self.ana, 2026, 3, 1))
        second = self.fortnight(self.ana, 2026, 3, 2)
        self.assertAmounts(second, {"DO_SAL": 32500.00, "DO_NETO": 30579.25})


@tagged("post_install", "-at_install")
class TestFortnightsAddUp(DoFortnightCase):
    """R59: for every worked example, and for a hire, an exit and a salary
    change in either fortnight, the two fortnights add up line by line to the
    monthly payslip, with D10 = proporcional and with segunda_quincena."""

    def setUp(self):
        super().setUp()
        for code, option in (
            ("D1", "horas"),
            ("D2", "ninguno"),
            ("D3", "tres_dias"),
            ("D4", "mitad"),
            ("D5", "si"),
            ("D6", "marginal"),
            ("D8", "reembolsar"),
            ("D9", "neto_tss"),
        ):
            self.use(code, option)

    def test_examples_a_b_c(self):
        """Tests 1-4: Ana, Bruno, Carla and Darío."""
        self.assertEqual(self.assertSumsToMonth(self.ana, 2026, 3)["DO_NETO"], 52967.35)
        self.assertSumsToMonth(self.bruno, 2026, 3)
        self.assertSumsToMonth(self.bruno, 2025, 5)
        self.assertSumsToMonth(self.carla, 2026, 3)
        self.assertSumsToMonth(self.dario, 2026, 3)
        self.assertSumsToMonth(self.dario, 2027, 3)

    def test_inputs(self):
        """Tests 5, 13 and 32: commissions, incentives (D6 marginal and
        anualizar_todo) and deductions, typed in either fortnight."""
        self.assertSumsToMonth(self.ana, 2026, 3, {"DO_COM": 10000.0})
        self.assertSumsToMonth(self.ana, 2026, 3, None, {"DO_COM": 10000.0})
        self.assertSumsToMonth(self.ana, 2026, 3, {"DO_INC": 10000.0})
        self.assertSumsToMonth(self.carla, 2026, 3, None, {"DO_INC": 20000.0})
        self.use("D6", "anualizar_todo")
        self.assertSumsToMonth(self.carla, 2026, 3, {"DO_INC": 20000.0})
        self.assertSumsToMonth(
            self.carla, 2026, 3, {"DO_ANT": 5000.0}, {"DO_VIAT": 1000.0}
        )

    def test_dependants_and_isr_situations(self):
        """Tests 12 and 25-29: dependants, another employer's pay, another
        withholding agent, ISR credits and a worker who does not contribute."""
        self.env["l10n_do.payroll.dependant"].create(
            {
                "employee_id": self.ana.id,
                "name": "Madre de prueba",
                "relationship": "parent",
                "date_start": D(2025, 12, 1),
            }
        )
        self.assertSumsToMonth(self.ana, 2026, 3)
        self.use("D5", "no")
        self.assertSumsToMonth(self.ana, 2026, 10)
        agent = self.env["l10n_do.payroll.withholding.agent"].create(
            {
                "employee_id": self.bruno.id,
                "date_from": D(2026, 1, 1),
                "kind": "esta_empresa",
                "other_employer_ids": [
                    Command.create(
                        {
                            "rnc": "199000048",
                            "name": "Otro Empleador de Prueba",
                            "monthly_pay": 30000.0,
                        }
                    )
                ],
            }
        )
        self.assertSumsToMonth(self.bruno, 2026, 3)
        self.use("D9", "tal_cual")
        self.assertSumsToMonth(self.bruno, 2026, 3)
        agent.write({"kind": "otro_agente", "agent_rnc": "199000048"})
        self.assertSumsToMonth(self.bruno, 2026, 3)
        for credit_type in ("saldo_favor_ir13", "gastos_educativos_ir18"):
            self.env["l10n_do.payroll.isr.credit"].create(
                {
                    "employee_id": self.dario.id,
                    "credit_type": credit_type,
                    "amount": 5000.0,
                    "date_notified": D(2026, 3, 5),
                    "dgii_reference": "PRUEBA-1",
                }
            )
        self.assertSumsToMonth(self.dario, 2026, 3)
        self.use("D8", "compensar")
        self.assertSumsToMonth(self.dario, 2026, 3)
        frank = self._employee(
            "Frank Extranjero Lima",
            60000.0,
            passport_id="X0000001",
            l10n_do_contributes=False,
        )
        self.assertSumsToMonth(frank, 2026, 3)

    def test_hire(self):
        """A hire in the first fortnight and in the second (tests 18 and
        R60), with each method of D1."""
        for option in ("horas", "dias_2383", "dias_calendario"):
            self.use("D1", option)
            for day in (10, 16, 20):
                with self.subTest(d1=option, hired=day):
                    self.ana.version_id.write(
                        {
                            "date_version": D(2026, 3, day),
                            "contract_date_start": D(2026, 3, day),
                        }
                    )
                    self.assertSumsToMonth(self.ana, 2026, 3)

    def test_exit(self):
        """An exit in the first fortnight and in the second (test 19), with
        each method of D1 and the minimum base of D2."""
        for option in ("horas", "dias_2383", "dias_calendario"):
            self.use("D1", option)
            for day in (5, 12, 15, 20):
                with self.subTest(d1=option, exit=day):
                    self.ana.version_id.contract_date_end = D(2026, 6, day)
                    self.assertSumsToMonth(self.ana, 2026, 6)
        self.use("D2", "siempre")
        self.assertSumsToMonth(self.ana, 2026, 6)
        self.use("D2", "proporcional")
        self.assertSumsToMonth(self.ana, 2026, 6)

    def test_salary_change(self):
        """A salary change in the first fortnight and in the second (test 20),
        with each method of D1."""
        version = self.ana.create_version(
            {"date_version": D(2026, 3, 16), "wage": 66000.0}
        )
        for option in ("horas", "dias_2383", "dias_calendario"):
            self.use("D1", option)
            for day in (10, 16, 25):
                with self.subTest(d1=option, change=day):
                    version.date_version = D(2026, 3, day)
                    self.assertSumsToMonth(self.ana, 2026, 3)

    def test_leave(self):
        """Tests 21-24: unpaid, sick and maternity leave in either fortnight,
        and the part-time minimum base."""
        self.leave(self.ana, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        self.leave(self.ana, "leave_type_sick", D(2026, 3, 23), D(2026, 3, 27))
        self.leave(self.maria, "leave_type_maternity", D(2026, 4, 1), D(2026, 4, 30))
        for option in ("horas", "dias_2383", "dias_calendario"):
            self.use("D1", option)
            self.assertSumsToMonth(self.ana, 2026, 3)
            self.assertSumsToMonth(self.maria, 2026, 4)
        for option in ("nada", "completo"):
            self.use("D3", option)
            self.use("D4", option)
            self.assertSumsToMonth(self.ana, 2026, 3)
            self.assertSumsToMonth(self.maria, 2026, 4)
        for option in ("siempre", "proporcional", "ninguno"):
            self.use("D2", option)
            self.assertSumsToMonth(self.pedro, 2026, 3)
