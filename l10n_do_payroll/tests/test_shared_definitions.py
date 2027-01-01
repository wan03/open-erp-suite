# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section A of specs/l10n_do_payroll_statutory_pay.md, step P1: ordinary
salary (R1), salary history (R2), service (R3), average daily wage (R4, D22),
daily and hourly rates (R5, R6), proportional parts (R7) and how values are
shown (R13), with the acceptance tests A1 to A5 and every worked amount of the
spec that needs only these definitions. Money is compared to the cent, daily
values to six decimals."""

from fractions import Fraction
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import D
from .statutory import NOTE, DoStatutoryCase, collector, statutory


@tagged("post_install", "-at_install")
class TestService(DoStatutoryCase):
    """R3: service in completed years, months and days."""

    def service(self, employee, day):
        result = employee.l10n_do_service(day)
        return (result.years, result.months, result.days)

    def test_a1_service(self):
        """A1 (R3): the service of the fixtures' people, and the anniversary of
        a start on 29 February."""
        self.assertEqual(self.ana.l10n_do_service(D(2026, 9, 30)).start, D(2021, 1, 4))
        self.assertEqual(self.service(self.ana, D(2026, 9, 30)), (5, 8, 27))
        self.leaves_on(self.sofia, D(2026, 6, 30))
        self.assertEqual(self.service(self.sofia, D(2026, 6, 30)), (0, 6, 0))
        self.assertEqual(self.service(self.luis, D(2026, 9, 30)), (0, 2, 15))
        self.assertEqual(self.service(self.rosa, D(2026, 9, 30)), (2, 7, 0))
        self.assertEqual(self.service(self.enrique, D(2026, 3, 10)), (1, 9, 10))
        rules = statutory()
        self.assertEqual(rules.anniversary(D(2024, 2, 29), 1), D(2025, 2, 28))
        self.assertEqual(rules.anniversary(D(2024, 2, 29), 4), D(2028, 2, 29))
        leap = rules.service(D(2024, 2, 29), D(2025, 2, 27))
        self.assertEqual((leap.years, leap.months, leap.days), (1, 0, 0))
        leap = rules.service(D(2024, 2, 29), D(2025, 2, 26))
        self.assertEqual((leap.years, leap.months, leap.days), (0, 11, 29))

    def test_r3_exact_and_more_than(self):
        """R3: "exactly N months" is T = start + N months - 1 day; "more than N
        months" is N months and at least one more day."""
        sofia = self.sofia.l10n_do_service(D(2026, 6, 30))
        self.assertTrue(sofia.exactly(6))
        self.assertTrue(sofia.more_than(5))
        self.assertFalse(sofia.more_than(6))
        rosa = self.rosa.l10n_do_service(D(2026, 9, 30))
        self.assertTrue(rosa.exactly(31))
        self.assertEqual(rosa.total_months, 31)
        luis = self.luis.l10n_do_service(D(2026, 9, 30))
        self.assertTrue(luis.more_than(2))
        self.assertFalse(luis.exactly(2))

    def test_r3_leave_is_service(self):
        """R3, CT art. 84: unpaid leave does not interrupt service."""
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 5, 1), D(2026, 5, 31))
        self.assertEqual(self.service(self.tomas, D(2026, 9, 30)), (1, 9, 0))


@tagged("post_install", "-at_install")
class TestOrdinarySalary(DoStatutoryCase):
    """R1, R2: ordinary salary from confirmed payslips and salary history."""

    def test_a2_payslip_wins_over_history(self):
        """A2 (R1, R2): the confirmed August payslip wins over August's history
        (S-W1, once); its overtime is not ordinary salary."""
        self.history(self.ana, (2025, 10), (2026, 8), 60000.0)
        august = self.payslip(self.ana, 2026, 8, inputs={"DO_HEX": 2025.00})
        self.assertAmounts(august, {"DO_SAL": 60000.00, "DO_HEX": 2025.00})
        august.action_payslip_done()
        found = collector()
        Payslip = self.env["hr.payslip"].with_context(lang="es_DO")
        total = Payslip.l10n_do_ordinary_salary(
            self.ana, D(2025, 10, 1), D(2026, 8, 31), collector=found
        )
        self.assertAlmostEqual(total, 660000.00, places=2)
        warnings = [message for code, message in found.warnings if code == "S-W1"]
        self.assertEqual(
            warnings,
            [
                "Ana Ficticia Pérez tiene nómina confirmada e historial para "
                "08/2026; se usó la nómina."
            ],
        )
        self.assertFalse(found.errors)
        detail = Payslip.l10n_do_ordinary_salary_months(
            self.ana, D(2025, 10, 1), D(2026, 8, 31)
        )
        august_row = [row for row in detail if row["month"] == D(2026, 8, 1)][0]
        self.assertEqual(august_row["source"], "payslips")
        self.assertMoney(august_row["amount"], 60000.00)

    def test_a3_missing_month(self):
        """A3 (R2): without the history of March 2026 the computation stops
        with S-E1 naming 03/2026; with history 0.00 it computes."""
        self.history(self.ana, (2025, 10), (2026, 8), 60000.0, skip={(2026, 3)})
        september = self.payslip(self.ana, 2026, 9)
        found = collector()
        Employee = self.ana.with_context(lang="es_DO")
        Employee.l10n_do_average_daily_wage(
            D(2026, 9, 30), payslip=september, collector=found
        )
        self.assertEqual(
            found.errors,
            [
                "Falta el salario ordinario de Ana Ficticia Pérez para 03/2026. "
                "Confirme las nóminas de esos meses o regístrelo en Nómina › "
                "Configuración › Historial de salario ordinario."
            ],
        )
        with self.assertRaises(UserError) as error:
            Employee.l10n_do_average_daily_wage(D(2026, 9, 30), payslip=september)
        self.assertIn("03/2026", str(error.exception))
        self.history(self.ana, (2026, 3), (2026, 3), 0.0)
        result = self.ana.l10n_do_average_daily_wage(D(2026, 9, 30), payslip=september)
        self.assertMoney(result.ordinary_salary, 660000.00)

    def test_r2_every_missing_month_named(self):
        """R2: S-E1 names every missing month of the service before the month
        being paid, and no month before the service."""
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        september = self.payslip(self.luis, 2026, 9)
        found = collector()
        self.env["hr.payslip"].l10n_do_ordinary_salary(
            self.luis,
            D(2025, 10, 1),
            D(2026, 9, 30),
            payslip=september,
            collector=found,
        )
        self.assertEqual(len(found.errors), 1)
        self.assertIn("07/2026", found.errors[0])
        self.assertNotIn("06/2026", found.errors[0])
        self.assertNotIn("09/2026", found.errors[0])

    def test_r1_proration_and_refunds(self):
        """R1: a payslip partly inside the dates counts for its calendar days
        inside them, history too; a refund counts negative."""
        self.history(self.ana, (2026, 9), (2026, 9), 60000.0)
        august = self.payslip(self.ana, 2026, 8)
        august.action_payslip_done()
        Payslip = self.env["hr.payslip"]
        total = Payslip.l10n_do_ordinary_salary(
            self.ana, D(2026, 8, 16), D(2026, 9, 15)
        )
        # 60,000.00 x 16/31 + 60,000.00 x 15/30
        self.assertAlmostEqual(total, 60967.74, places=2)
        august.with_context(l10n_do_reversal_reason="Prueba").sudo().refund_sheet()
        self.assertTrue(august.l10n_do_reversed)
        total = Payslip.l10n_do_ordinary_salary(
            self.ana, D(2026, 8, 1), D(2026, 8, 31)
        )
        self.assertAlmostEqual(total, 0.0, places=2)

    def test_r1_payslip_being_computed(self):
        """R1: the payslip being computed adds its own ordinary lines, not its
        other lines, and is not counted twice once confirmed."""
        self.history(self.ana, (2026, 1), (2026, 2), 60000.0)
        march = self.payslip(
            self.ana, 2026, 3, inputs={"DO_COM": 10000.0, "DO_INC": 5000.0}
        )
        Payslip = self.env["hr.payslip"]
        total = Payslip.l10n_do_ordinary_salary(
            self.ana, D(2026, 1, 1), D(2026, 3, 31), payslip=march
        )
        self.assertAlmostEqual(total, 190000.00, places=2)
        march.action_payslip_done()
        total = Payslip.l10n_do_ordinary_salary(
            self.ana, D(2026, 1, 1), D(2026, 3, 31), payslip=march
        )
        self.assertAlmostEqual(total, 190000.00, places=2)

    def test_r1_payslip_of_part_of_the_service(self):
        """R1: a payslip counts for the days of its period the employee was in
        service: Enrique's first fortnight of March 2026 pays 1 to 10 March and
        counts whole in a window ending on 10 March."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        self.leaves_on(self.enrique, D(2026, 3, 10))
        first = self.fortnight(self.enrique, D(2026, 3, 1), D(2026, 3, 15))
        self.assertAmounts(first, {"DO_SAL": 20454.55})
        total = self.env["hr.payslip"].l10n_do_ordinary_salary(
            self.enrique, D(2026, 3, 1), D(2026, 3, 10), payslip=first
        )
        self.assertAlmostEqual(total, 20454.55, places=2)


@tagged("post_install", "-at_install")
class TestSalaryHistory(DoStatutoryCase):
    """R2: the salary history a payroll manager enters."""

    def test_r2_history_record(self):
        """R2: month, amount and a required note; zero is valid; the month is
        kept as its first day; one entry per employee and month; the user and
        moment are recorded."""
        History = self.env["l10n_do.payroll.salary.history"].with_user(self.manager)
        entry = History.create(
            {
                "employee_id": self.bruno.id,
                "month": D(2025, 12, 17),
                "amount": 0.0,
                "note": NOTE,
            }
        )
        self.assertEqual(entry.month, D(2025, 12, 1))
        self.assertEqual(entry.amount, 0.0)
        self.assertEqual(entry.company_id, self.company)
        self.assertEqual(entry.user_id, self.manager)
        self.assertTrue(entry.create_date)
        self.assertEqual(entry.display_name, "Bruno Inventado Gómez 12/2025")
        with self.assertRaises(ValidationError):
            History.create(
                {
                    "employee_id": self.bruno.id,
                    "month": D(2025, 11, 1),
                    "amount": 1.0,
                    "note": " ",
                }
            )
        with self.assertRaises(ValidationError):
            History.create(
                {
                    "employee_id": self.bruno.id,
                    "month": D(2025, 12, 5),
                    "amount": 1.0,
                    "note": NOTE,
                }
            )

    def test_r2_access(self):
        """R2, R90: payroll managers enter history; payroll officers read it;
        HR users do not see it."""
        entry = self.history(self.bruno, (2025, 12), (2025, 12), 300000.0)
        self.assertEqual(entry.with_user(self.officer).amount, 300000.0)
        with self.assertRaises(AccessError):
            self.env["l10n_do.payroll.salary.history"].with_user(self.officer).create(
                {
                    "employee_id": self.bruno.id,
                    "month": D(2025, 11, 1),
                    "amount": 1.0,
                    "note": NOTE,
                }
            )
        with self.assertRaises(AccessError):
            entry.with_user(self.hr_user).read(["amount"])

    def test_r2_spanish(self):
        """R2, R91: the menu and the labels are Spanish."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        self.assertEqual(
            es.ref("l10n_do_payroll.menu_salary_history").name,
            "Historial de salario ordinario",
        )
        self.assertEqual(
            es.ref("l10n_do_payroll.menu_salary_history").parent_id,
            es.ref("payroll.payroll_menu_configuration"),
        )
        fields = es["l10n_do.payroll.salary.history"]._fields
        labels = {
            name: fields[name]._description_string(es)
            for name in ("month", "amount", "note", "employee_id")
        }
        self.assertEqual(
            labels,
            {
                "month": "Mes",
                "amount": "Salario ordinario",
                "note": "Fuente",
                "employee_id": "Empleado",
            },
        )


@tagged("post_install", "-at_install")
class TestAverageDailyWage(DoStatutoryCase):
    """R4: the average daily wage of the last year, with D22."""

    def test_a4_ana(self):
        """A4 (R4, D22): Ana, T 2026-09-30: window 2025-10-01 to 2026-09-30,
        ordinary salary 720,000.00 over 12 months, 2,517.834662; no D22 needed
        without unpaid leave."""
        self.history(self.ana, (2025, 10), (2026, 8), 60000.0)
        september = self.payslip(self.ana, 2026, 9)
        found = collector()
        result = self.ana.l10n_do_average_daily_wage(
            D(2026, 9, 30), payslip=september, collector=found
        )
        self.assertEqual(
            (result.window_start, result.window_end), (D(2025, 10, 1), D(2026, 9, 30))
        )
        self.assertMoney(result.ordinary_salary, 720000.00)
        self.assertEqual(result.months, 12)
        self.assertEqual(self.rate(result.value), "2,517.834662")
        self.assertNotIn("D22", found.decisions)
        self.assertFalse(found.errors)
        self.assertIn("DO_DIVISOR_DIARIO", found.figures)
        # Appendix D and E1: notice 28 days, severance 128 days.
        self.assertMoney(self.amount(28, result.value), 70499.37)
        self.assertMoney(self.amount(128, result.value), 322282.84)

    def test_a5_enrique(self):
        """A5 (R4): Enrique, fortnightly, T 2026-03-10: March 2025 counts 21/31
        of its history; 12 months; with the salary of 1 to 10 March the
        ordinary salary is 721,099.71 and the average 2,521.680344. E6: notice
        28 days, severance 34 days, and the same with D1 ``dias_2383`` and
        ``dias_calendario``."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        self.history(self.enrique, (2025, 3), (2026, 2), 60000.0)
        self.leaves_on(self.enrique, D(2026, 3, 10))
        # The spec shows the six decimals of the average for ``horas`` only; the
        # other two follow from the same unrounded sum (the history of March 2025
        # counts 40,645.161290...), and give the spec's notice and severance.
        cases = (
            ("horas", 20454.55, "2,521.680344", 70607.05, 85737.13),
            ("dias_2383", 18883.76, "2,516.187303", 70453.24, 85550.37),
            ("dias_calendario", 20000.00, "2,520.090786", 70562.54, 85683.09),
        )
        for option, salary, average, notice, severance in cases:
            with self.subTest(option=option):
                self.answer("D1", option, D(2025, 1, 1))
                first = self.fortnight(self.enrique, D(2026, 3, 1), D(2026, 3, 15))
                self.assertAmounts(first, {"DO_SAL": salary})
                result = self.enrique.l10n_do_average_daily_wage(
                    D(2026, 3, 10), payslip=first
                )
                self.assertEqual(
                    (result.window_start, result.window_end),
                    (D(2025, 3, 11), D(2026, 3, 10)),
                )
                self.assertEqual(result.months, 12)
                self.assertEqual(self.rate(result.value), average)
                self.assertMoney(self.amount(28, result.value), notice)
                self.assertMoney(self.amount(34, result.value), severance)
                if option == "horas":
                    self.assertMoney(result.ordinary_salary, 721099.71)
                    rows = self.env["hr.payslip"].l10n_do_ordinary_salary_months(
                        self.enrique,
                        result.window_start,
                        result.window_end,
                        payslip=first,
                    )
                    self.assertEqual(rows[0]["month"], D(2025, 3, 1))
                    self.assertEqual(rows[0]["source"], "history")
                    self.assertMoney(rows[0]["amount"], 40645.16)

    def test_r4_rosa_raise(self):
        """R4 and E4: Rosa, raise in July: 738,000.00 ÷ 12 ÷ 23.83 =
        2,580.780529; notice 8 days 20,646.24; severance 55 days 141,942.93."""
        self.history(self.rosa, (2025, 10), (2026, 6), 60000.0)
        self.history(self.rosa, (2026, 7), (2026, 8), 66000.0)
        september = self.payslip(self.rosa, 2026, 9)
        result = self.rosa.l10n_do_average_daily_wage(
            D(2026, 9, 30), payslip=september
        )
        self.assertMoney(result.ordinary_salary, 738000.00)
        self.assertEqual(self.rate(result.value), "2,580.780529")
        self.assertMoney(self.amount(8, result.value), 20646.24)
        self.assertMoney(self.amount(55, result.value), 141942.93)

    def test_r4_irene_both_ends_of_a_month(self):
        """R4 and E11: Irene, T 2026-08-14: the window starts on 15 August 2025
        (17/31 of its month) and ends with 1 to 14 August 2026 paid 18,723.40
        (88 of 188 hours): 1,680.860553; the worker's notice of 28 days is
        47,064.10."""
        self.history(self.irene, (2025, 8), (2026, 7), 40000.0)
        self.leaves_on(self.irene, D(2026, 8, 14))
        august = self.payslip(self.irene, 2026, 8)
        self.assertAmounts(august, {"DO_SAL": 18723.40})
        result = self.irene.l10n_do_average_daily_wage(
            D(2026, 8, 14), payslip=august
        )
        self.assertEqual(result.window_start, D(2025, 8, 15))
        self.assertEqual(result.months, 12)
        self.assertMoney(result.ordinary_salary, 480658.88)
        self.assertEqual(self.rate(result.value), "1,680.860553")
        self.assertMoney(self.amount(28, result.value), 47064.10)

    def test_r4_window_from_the_service_start(self):
        """R4: a window that would start before the service starts with it, and
        counts the months worked: Luis, T 2026-09-30, 16/31 + 2 months."""
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        self.leaves_on(self.luis, D(2026, 9, 30))
        september = self.payslip(self.luis, 2026, 9)
        result = self.luis.l10n_do_average_daily_wage(
            D(2026, 9, 30), payslip=september
        )
        self.assertEqual(result.window_start, D(2026, 7, 16))
        self.assertEqual(result.months, Fraction(16, 31) + 2)
        self.assertMoney(result.ordinary_salary, 112500.00)

    def test_r4_d22_unpaid_leave(self):
        """R4, D22 and E5: Tomás, unpaid leave all of May 2026 (history 0.00):
        computing stops naming D22; ``meses_calendario``: 12 months,
        2,308.015107, notice 64,624.42, severance 78,472.51;
        ``meses_con_salario``: 11 months, 2,517.834662, 70,499.37 and
        85,606.38."""
        self.history(self.tomas, (2025, 10), (2026, 8), 60000.0, skip={(2026, 5)})
        self.history(self.tomas, (2026, 5), (2026, 5), 0.0)
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 5, 1), D(2026, 5, 31))
        september = self.payslip(self.tomas, 2026, 9)
        found = collector()
        self.tomas.with_context(lang="es_DO").l10n_do_average_daily_wage(
            D(2026, 9, 30), payslip=september, collector=found
        )
        self.assertEqual(found.missing_decisions, ["D22"])
        self.assertIn(
            "¿Cómo cuentan los meses con licencia sin sueldo en el salario diario "
            "promedio?",
            found.errors[0],
        )
        cases = (
            ("meses_calendario", 12, "2,308.015107", 64624.42, 78472.51),
            ("meses_con_salario", 11, "2,517.834662", 70499.37, 85606.38),
        )
        for option, count, average, notice, severance in cases:
            with self.subTest(option=option):
                self.answer("D22", option, D(2025, 1, 1))
                found = collector()
                result = self.tomas.l10n_do_average_daily_wage(
                    D(2026, 9, 30), payslip=september, collector=found
                )
                self.assertEqual(found.decisions["D22"].option_id.code, option)
                self.assertMoney(result.ordinary_salary, 660000.00)
                self.assertEqual(result.months, count)
                self.assertEqual(self.rate(result.value), average)
                self.assertMoney(self.amount(28, result.value), notice)
                self.assertMoney(self.amount(34, result.value), severance)

    def test_r10_d22_shipped(self):
        """R10: D22 is shipped with its options in order, each with its basis,
        none chosen, in Spanish."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        decision = es["l10n_do.payroll.decision"].search([("code", "=", "D22")])
        self.assertEqual(
            decision.question,
            "¿Cómo cuentan los meses con licencia sin sueldo en el salario diario "
            "promedio?",
        )
        self.assertEqual(
            decision.option_ids.mapped("code"),
            ["meses_calendario", "meses_con_salario"],
        )
        self.assertTrue(all(decision.option_ids.mapped("basis")))
        self.assertFalse(
            self.env["l10n_do.payroll.decision.answer"].search(
                [("decision_id", "=", decision.id)]
            )
        )


@tagged("post_install", "-at_install")
class TestRates(DoStatutoryCase):
    """R5, R6: daily and hourly rates; Appendix D's products."""

    def test_r5_daily_rate(self):
        """R5 and Appendix D: 60,000.00 ÷ 23.83 = 2,517.834662, and the amounts
        of the spec that multiply a daily rate."""
        rate = self.ana.l10n_do_daily_rate(D(2026, 9, 30))
        self.assertEqual(self.rate(rate), "2,517.834662")
        for days, expected in (
            (28, 70499.37),
            (128, 322282.84),
            (9, 22660.51),
            (14, 35249.69),
            (18, 45321.02),
            (8, 20142.68),
            (3, 7553.50),
        ):
            with self.subTest(days=days):
                self.assertMoney(self.amount(days, rate), expected)
        cases = (
            (self.enrique, D(2026, 3, 10), 10, 25178.35),
            (self.sofia, D(2026, 6, 30), 7, 11749.90),
            (self.sofia, D(2026, 6, 30), 13, 21821.23),
            (self.sofia, D(2026, 6, 30), 6, 10071.34),
            (self.marta, D(2026, 9, 30), 40, 83927.82),
            (self.marta, D(2026, 9, 30), 30, 62945.87),
            (self.marta, D(2026, 9, 30), 7, 14687.37),
            (self.ramon, D(2026, 5, 31), 65, 81829.63),
            (self.ramon, D(2026, 5, 31), 60, 75535.04),
            (self.pablo, D(2026, 4, 15), 12, 17624.84),
            (self.irene, D(2026, 8, 14), 8, 13428.45),
            (self.hugo, D(2026, 9, 30), 826, 1733109.53),
        )
        for employee, day, days, expected in cases:
            with self.subTest(employee=employee.name, days=days):
                rate = employee.l10n_do_daily_rate(day)
                self.assertMoney(self.amount(days, rate), expected)

    def test_r5_reference_day(self):
        """R5 and D3, E4: the wage of the version in force on the reference
        day: Rosa's 66,000.00 from July, × 14 = 38,774.65 and × 21 =
        58,161.98; 60,000.00 before."""
        rate = self.rosa.l10n_do_daily_rate(D(2026, 8, 2))
        self.assertEqual(self.rate(rate), "2,769.618128")
        self.assertMoney(self.amount(14, rate), 38774.65)
        self.assertMoney(self.amount(21, rate), 58161.98)
        self.assertEqual(
            self.rate(self.rosa.l10n_do_daily_rate(D(2026, 6, 30))), "2,517.834662"
        )

    def test_r6_hourly_rate(self):
        """R6: on "Jornada RD 44 horas" the normal day is 8 hours: 47,660.00 ÷
        23.83 ÷ 8 = 250.00."""
        rate = self.eva.l10n_do_hourly_rate(D(2026, 3, 2))
        self.assertEqual(self.rate(rate), "250.000000")
        self.assertMoney(self.amount(6 * 1.35, rate), 2025.00)


@tagged("post_install", "-at_install")
class TestProportionalParts(DoStatutoryCase):
    """R7: proportional parts defined once."""

    def test_r7_1_christmas(self):
        """R7.1: the ordinary salary of the year up to the end of the contract
        or of the year, ÷ 12 (B2, B4, B5, B6, E1, E4-E11)."""
        # B2: a leaver on 2026-07-31 with 60,000.00 a month from January.
        self.history(self.marta, (2026, 1), (2026, 7), 60000.0)
        self.leaves_on(self.marta, D(2026, 7, 31))
        result = self.marta.l10n_do_christmas_proportional(2026)
        self.assertMoney(result.ordinary_salary, 420000.00)
        self.assertMoney(result.amount, 35000.00)
        # B4: 60,000.00 from January to June and 66,000.00 from July.
        self.history(self.bruno, (2026, 1), (2026, 6), 60000.0)
        self.history(self.bruno, (2026, 7), (2026, 12), 66000.0)
        self.assertMoney(
            self.bruno.l10n_do_christmas_proportional(2026).amount, 63000.00
        )
        # B5: Tomás's March payslip paid 47,500.00 (unpaid leave 9-13 March).
        self.history(self.tomas, (2026, 1), (2026, 12), 60000.0, skip={(2026, 3)})
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        march = self.payslip(self.tomas, 2026, 3)
        self.assertAmounts(march, {"DO_SAL": 47500.00})
        march.action_payslip_done()
        self.assertMoney(
            self.tomas.l10n_do_christmas_proportional(2026).amount, 58958.33
        )

    def test_r7_1_christmas_of_leavers(self):
        """R7.1 with the salary of the last period (B6, E1, E4, E6, E7, E9,
        E10, E11)."""
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        self.history(self.rosa, (2026, 1), (2026, 6), 60000.0)
        self.history(self.rosa, (2026, 7), (2026, 8), 66000.0)
        cases = (
            # employee, T, salary of T's payslip, Christmas amount
            (self.luis, D(2026, 9, 30), 45000.00, 9375.00),
            (self.rosa, D(2026, 9, 30), 66000.00, 46500.00),
            (self.ana, D(2026, 9, 30), 60000.00, 45000.00),
            (self.sofia, D(2026, 6, 30), 40000.00, 20000.00),
            (self.marta, D(2026, 9, 30), 50000.00, 37500.00),
            (self.ramon, D(2026, 5, 31), 30000.00, 12500.00),
            (self.pablo, D(2026, 4, 15), 17500.00, 10208.33),
            (self.irene, D(2026, 8, 14), 18723.40, 24893.62),
        )
        for employee, end, salary, expected in cases:
            with self.subTest(employee=employee.name):
                if employee not in (self.luis, self.rosa):
                    self.history(
                        employee,
                        (2026, 1),
                        (2026, end.month - 1),
                        employee.version_id.wage,
                    )
                self.leaves_on(employee, end)
                slip = self.payslip(employee, end.year, end.month)
                self.assertAmounts(slip, {"DO_SAL": salary})
                result = employee.l10n_do_christmas_proportional(2026, payslip=slip)
                self.assertMoney(result.amount, expected)
        # E6: Enrique, fortnightly, T 2026-03-10.
        self.answer("D10", "proporcional", D(2025, 1, 1))
        self.history(self.enrique, (2026, 1), (2026, 2), 60000.0)
        self.leaves_on(self.enrique, D(2026, 3, 10))
        for option, expected in (
            ("horas", 11704.55),
            ("dias_2383", 11573.65),
            ("dias_calendario", 11666.67),
        ):
            with self.subTest(option=option):
                self.answer("D1", option, D(2025, 1, 1))
                first = self.fortnight(self.enrique, D(2026, 3, 1), D(2026, 3, 15))
                result = self.enrique.l10n_do_christmas_proportional(
                    2026, payslip=first
                )
                self.assertMoney(result.amount, expected)

    def test_r7_1_e5_unpaid_month(self):
        """R7.1 and E5: Tomás with May 2026 unpaid (history 0.00): 480,000.00 ÷
        12 = 40,000.00."""
        self.history(self.tomas, (2026, 1), (2026, 8), 60000.0, skip={(2026, 5)})
        self.history(self.tomas, (2026, 5), (2026, 5), 0.0)
        self.leaves_on(self.tomas, D(2026, 9, 30))
        september = self.payslip(self.tomas, 2026, 9)
        result = self.tomas.l10n_do_christmas_proportional(2026, payslip=september)
        self.assertMoney(result.ordinary_salary, 480000.00)
        self.assertMoney(result.amount, 40000.00)

    def test_r7_2_vacation_scale(self):
        """R7.2, CT art. 180: 6 to 12 days for "more than" 5 to 11 months of
        the service year in progress (E1, E4-E8, E10, E11)."""
        rules = statutory()
        cases = (
            (self.ana, D(2026, 9, 30), 9),
            (self.enrique, D(2026, 3, 10), 10),
            (self.rosa, D(2026, 9, 30), 7),
            (self.sofia, D(2026, 6, 30), 6),
            (self.marta, D(2026, 9, 30), 7),
            (self.pablo, D(2026, 4, 15), 12),
            (self.irene, D(2026, 8, 14), 8),
            (self.tomas, D(2026, 9, 30), 9),
            (self.luis, D(2026, 9, 30), 0),
        )
        for employee, end, days in cases:
            with self.subTest(employee=employee.name):
                service = employee.l10n_do_service(end)
                self.assertEqual(rules.vacation_proportional_days(service), days)
        start = D(2025, 1, 1)
        for end, days in (
            (D(2025, 5, 31), 0),  # exactly 5 months
            (D(2025, 6, 1), 6),  # 5 months and 1 day
            (D(2025, 12, 1), 12),  # 11 months and 1 day
            (D(2025, 12, 31), 0),  # exactly 1 year: a completed year
            (D(2026, 6, 1), 6),  # 1 year, 5 months and 1 day
        ):
            with self.subTest(end=end):
                service = rules.service(start, end)
                self.assertEqual(rules.vacation_proportional_days(service), days)

    def test_r7_3_severance_fraction(self):
        """R7.3, CT art. 80: a fraction over 3 months pays 6 days, over 6
        months 13; D21 at exactly 3 or 6 months."""
        rules = statutory()
        asked = []

        def decide(option):
            def ask(code):
                asked.append(code)
                return option

            return ask

        for employee, end, days in (
            (self.ana, D(2026, 9, 30), 13),
            (self.rosa, D(2026, 9, 30), 13),
            (self.tomas, D(2026, 9, 30), 13),
            (self.enrique, D(2026, 3, 10), 13),
            (self.hugo, D(2026, 9, 30), 6),
        ):
            with self.subTest(employee=employee.name):
                service = employee.l10n_do_service(end)
                self.assertEqual(
                    rules.severance_fraction_days(service, decide("mayor")), days
                )
        self.assertFalse(asked)
        start = D(2025, 1, 1)
        for end, mayor, menor in (
            (D(2026, 3, 31), 6, 0),  # 1 year and exactly 3 months
            (D(2026, 6, 30), 13, 6),  # 1 year and exactly 6 months
        ):
            with self.subTest(end=end):
                service = rules.service(start, end)
                self.assertEqual(
                    rules.severance_fraction_days(service, decide("mayor")), mayor
                )
                self.assertEqual(
                    rules.severance_fraction_days(service, decide("menor")), menor
                )
        self.assertEqual(asked, ["D21"] * 4)
        for end, days in (
            (D(2026, 3, 30), 0),  # 2 months and 30 days
            (D(2026, 4, 1), 6),
            (D(2026, 7, 1), 13),
        ):
            with self.subTest(end=end):
                service = rules.service(start, end)
                self.assertEqual(
                    rules.severance_fraction_days(service, decide("menor")), days
                )
        self.assertEqual(len(asked), 4)

    def test_r7_4_assistance_fraction(self):
        """R7.4 with D23 (E8, E9): Marta, 7 months beyond the years: 10 days
        by analogy, none with completed years only; Ramón, 4 months: 5 or
        none."""
        rules = statutory()
        asked = []

        def decide(answers):
            def ask(code):
                asked.append(code)
                return answers[code]

            return ask

        analogy = {"D23": "fraccion_por_analogia", "D21": "mayor"}
        only_years = {"D23": "solo_anios_completos", "D21": "mayor"}
        marta = self.marta.l10n_do_service(D(2026, 9, 30))
        ramon = self.ramon.l10n_do_service(D(2026, 5, 31))
        self.assertEqual((ramon.years, ramon.months, ramon.days), (4, 4, 0))
        self.assertEqual(rules.assistance_fraction_days(marta, decide(analogy)), 10)
        self.assertEqual(
            rules.assistance_fraction_days(marta, decide(only_years)), 0
        )
        self.assertEqual(rules.assistance_fraction_days(ramon, decide(analogy)), 5)
        self.assertEqual(asked, ["D23"] * 3)
        # Not needed up to 3 months beyond the years; D21 at exactly 6.
        start = D(2025, 1, 1)
        asked.clear()
        self.assertEqual(
            rules.assistance_fraction_days(
                rules.service(start, D(2026, 3, 31)), decide(analogy)
            ),
            0,
        )
        self.assertFalse(asked)
        exact = rules.service(start, D(2026, 6, 30))
        self.assertEqual(rules.assistance_fraction_days(exact, decide(analogy)), 10)
        self.assertEqual(
            rules.assistance_fraction_days(exact, decide(dict(analogy, D21="menor"))),
            5,
        )
        self.assertEqual(asked, ["D23", "D21", "D23", "D21"])


@tagged("post_install", "-at_install")
class TestDisplay(DoStatutoryCase):
    """R13: days with up to two decimals, hours with two, daily and hourly
    values with six, amounts to the cent."""

    def test_r13_formats(self):
        rules = statutory()
        rate = self.ana.l10n_do_daily_rate(D(2026, 9, 30))
        self.assertEqual(rules.format_rate(rate), "2,517.834662")
        self.assertEqual(rules.format_days(14), "14")
        self.assertEqual(rules.format_days(10.5), "10.5")
        self.assertEqual(rules.format_days(Fraction(1, 3)), "0.33")
        self.assertEqual(rules.format_hours(8), "8.00")
        self.assertEqual(rules.format_hours(1.5), "1.50")
        self.assertEqual(rules.format_amount(self.amount(28, rate)), "70,499.37")
        self.assertEqual(rules.format_month(D(2026, 3, 1)), "03/2026")
        precision = self.env.ref("l10n_do_payroll.decimal_daily_value")
        self.assertEqual(precision.digits, 6)


@tagged("post_install", "-at_install")
class TestExtensionPoints(DoStatutoryCase):
    """The public helpers that the Christmas, overtime, vacation and
    termination modules build on (named in readme/DESCRIPTION.md)."""

    def test_ordinary_salary_months_is_the_source(self):
        """``l10n_do_ordinary_salary`` adds up the rows of
        ``l10n_do_ordinary_salary_months``: a module that overrides the rows
        (for example to project a month, R22) changes every use."""
        self.history(self.ana, (2026, 1), (2026, 2), 60000.0)
        Payslip = type(self.env["hr.payslip"])
        original = Payslip.l10n_do_ordinary_salary_months

        def projected(
            model, employee, date_from, date_to, payslip=None, collector=None
        ):
            rows = original(model, employee, date_from, date_to, payslip, collector)
            return [dict(row, amount=row["amount"] * 2) for row in rows]

        with patch.object(Payslip, "l10n_do_ordinary_salary_months", projected):
            total = self.env["hr.payslip"].l10n_do_ordinary_salary(
                self.ana, D(2026, 1, 1), D(2026, 2, 28)
            )
        self.assertAlmostEqual(total, 240000.00, places=2)
        with patch.object(Payslip, "l10n_do_ordinary_salary_months", projected):
            result = self.ana.l10n_do_christmas_proportional(
                2026, date_to=D(2026, 2, 28)
            )
        self.assertMoney(result.amount, 20000.00)

    def test_helpers_record_what_they_use(self):
        """Every helper records in the collector the figures and decisions it
        used, for the payslip's snapshot (H3 R18, R22), and stops through it
        (H3 R13)."""
        found = collector()
        self.ana.l10n_do_daily_rate(D(2026, 9, 30), collector=found)
        self.assertIn("DO_DIVISOR_DIARIO", found.figures)
        found = collector()
        self.eva.l10n_do_hourly_rate(D(2026, 3, 2), collector=found)
        self.assertIn("DO_DIVISOR_DIARIO", found.figures)
        found = collector()
        self.bruno.l10n_do_christmas_proportional(2026, collector=found)
        self.assertEqual(len(found.errors), 1)
        self.assertIn("01/2026", found.errors[0])
        self.assertIn("12/2026", found.errors[0])

    def test_service_of_an_employee_without_version(self):
        """``l10n_do_service`` answers None for a day before any version."""
        self.assertIsNone(self.luis.l10n_do_service(D(2026, 7, 15)))
