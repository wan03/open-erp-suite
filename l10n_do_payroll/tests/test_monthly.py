# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sections E and F of specs/l10n_do_payroll.md: the monthly payslip, with the
acceptance tests 1-13 and 25-29. Every amount is compared to the cent."""

from datetime import datetime

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import D, DoPayrollCase

EXAMPLE_A = {
    "DO_SAL": 60000.00,
    "DO_BRUTO": 60000.00,
    "DO_BASE_TSS": 60000.00,
    "DO_BASE_INFOTEP": 60000.00,
    "DO_SFS": 1824.00,
    "DO_AFP": 1722.00,
    "DO_DEP": None,
    "DO_BASE_ISR": 56454.00,
    "DO_ISR_BRUTO": 3486.65,
    "DO_CRED_IR13": None,
    "DO_CRED_IR18": None,
    "DO_ISR": 3486.65,
    "DO_TOTAL_DESC": 7032.65,
    "DO_NETO": 52967.35,
    "DO_SFS_PAT": 4254.00,
    "DO_AFP_PAT": 4260.00,
    "DO_SRL": 660.00,
    "DO_INFOTEP": 600.00,
    "DO_COSTO_PAT": 9774.00,
}


class DoMonthlyCase(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._setup_people()
        cls._spanish()

    def checks(self, slip, severity=None):
        checks = slip.l10n_do_check_ids
        if severity:
            checks = checks.filtered(lambda c: c.severity == severity)
        return checks

    def compute_error(self, slip):
        """The message that stops the computation of ``slip``, in Spanish."""
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").compute_sheet()
        self.assertFalse(slip.line_ids, "no payslip is left half computed (R69)")
        return str(error.exception)

    def _dependant(self, employee):
        """Her mother, an additional dependant from 2025-12-01 (test 12)."""
        return self.env["l10n_do.payroll.dependant"].create(
            {
                "employee_id": employee.id,
                "name": "Madre de prueba",
                "relationship": "parent",
                "date_start": D(2025, 12, 1),
            }
        )

    def new_payslip(self, employee, year, month, inputs=None):
        return self.payslip(employee, year, month, inputs=inputs, compute=False)


@tagged("post_install", "-at_install")
class TestExamples(DoMonthlyCase):
    """Acceptance tests 1-5: the survey's examples A, B and C."""

    def test_01_example_a(self):
        """Test 1 (R21, R40, R43-R46, R51, R53, R55, R98): Ana, March 2026, on a
        company with no decision answered."""
        self.assertFalse(self.env["l10n_do.payroll.decision.answer"].search([]))
        slip = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(slip, EXAMPLE_A)
        self.assertFalse(self.checks(slip, "error") | self.checks(slip, "warning"))
        self.assertFalse(slip.l10n_do_decision_ids, "no decision was needed")
        # R98: the values later items read.
        self.assertEqual(
            (
                slip.l10n_do_base_tss,
                slip.l10n_do_base_infotep,
                slip.l10n_do_base_isr,
                slip.l10n_do_isr_before_credits,
                slip.l10n_do_credit_ir13,
                slip.l10n_do_credit_ir18,
                slip.l10n_do_isr_withheld,
                slip.l10n_do_other_employers_pay,
                slip.l10n_do_other_pay_total,
                slip.l10n_do_dependant_count,
                slip.l10n_do_dependant_charge,
            ),
            (60000.0, 60000.0, 56454.0, 3486.65, 0.0, 0.0, 3486.65, 0.0, 0.0, 0, 0.0),
        )
        self.assertFalse(slip.l10n_do_agent_rnc)
        self.assertFalse(slip.l10n_do_exempt_income)
        self.assertEqual(
            (slip.l10n_do_id_type, slip.l10n_do_id_number), ("cedula", "99900000011")
        )
        self.assertEqual(slip.l10n_do_sfs_base, 60000.0)
        # R18: the figures it used.
        codes = set(slip.l10n_do_figure_ids.mapped("code"))
        self.assertLessEqual(
            {
                "DO_SMN",
                "DO_TOPE_SFS_SMN",
                "DO_TOPE_AFP_SMN",
                "DO_TOPE_SRL_SMN",
                "DO_SFS_EMPLEADO",
                "DO_SFS_EMPLEADOR",
                "DO_AFP_EMPLEADO",
                "DO_AFP_EMPLEADOR",
                "DO_INFOTEP_EMPLEADOR",
                "DO_SRL_RATE",
                "DO_ISR_ESCALA",
            },
            codes,
        )
        smn = slip.l10n_do_figure_ids.filtered(lambda f: f.code == "DO_SMN")
        self.assertEqual((smn.value, smn.date_from), ("23223.0", D(2026, 2, 1)))

    def test_02_example_b(self):
        """Test 2 (R45, R46, R51, R55): Bruno, March 2026, above the SFS cap."""
        slip = self.payslip(self.bruno, 2026, 3)
        self.assertAmounts(
            slip,
            {
                "DO_SFS": 7059.79,
                "DO_AFP": 8610.00,
                "DO_BASE_ISR": 284330.21,
                "DO_ISR": 59665.49,
                "DO_NETO": 224664.72,
                "DO_SFS_PAT": 16465.11,
                "DO_AFP_PAT": 21300.00,
                "DO_SRL": 1021.81,
                "DO_INFOTEP": 3000.00,
            },
        )
        self.assertEqual(slip.l10n_do_sfs_base, 232230.0)
        self.assertEqual(slip.l10n_do_srl_base, 92892.0)

    def test_03_bruno_may_2025(self):
        """Test 3 (R10, R45, R46): Bruno, May 2025, with the SMN of 21,674.80."""
        slip = self.payslip(self.bruno, 2025, 5)
        self.assertAmounts(
            slip,
            {
                "DO_SFS": 6589.14,
                "DO_AFP": 8610.00,
                "DO_ISR": 59783.15,
                "DO_NETO": 225017.71,
                "DO_SRL": 953.69,
            },
        )
        self.assertEqual(slip.l10n_do_sfs_base, 216748.0)
        self.assertEqual(slip.l10n_do_srl_base, 86699.2)

    def test_04_example_c(self):
        """Test 4 (R51, R55): Carla and Darío, March 2026; Darío, March 2027 with
        the 2027 scale. Carla's TSS base is below the medium company's minimum
        wage, so her payslip needs D2 (R21, R67): it stops until D2 is answered,
        and the amounts of test 4 are those of D2 = ninguno."""
        carla = self.new_payslip(self.carla, 2026, 3)
        self.assertIn("D2", self.compute_error(carla))
        self.answer("D2", "ninguno", D(2026, 1, 1))
        carla.compute_sheet()
        self.assertAmounts(
            carla,
            {"DO_SFS": 760.00, "DO_AFP": 717.50, "DO_ISR": 0.00, "DO_NETO": 23522.50},
        )
        self.assertEqual(carla.l10n_do_decision_ids.code, "D2")
        dario = self.payslip(self.dario, 2026, 3)
        self.assertAmounts(
            dario,
            {
                "DO_SFS": 1216.00,
                "DO_AFP": 1148.00,
                "DO_ISR": 442.65,
                "DO_NETO": 37193.35,
            },
        )
        dario = self.payslip(self.dario, 2027, 3)
        self.assertAmounts(dario, {"DO_ISR": 0.00, "DO_NETO": 37636.00})
        self.assertIn("D-W1", self.checks(dario, "warning").mapped("code"))

    def test_05_commission_and_incentive(self):
        """Test 5 (R38, R44, R51): a commission counts for the TSS and INFOTEP
        bases; an incentive only for ISR, annualised or marginal (D6)."""
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_COM": 10000.0})
        self.assertAmounts(
            slip,
            {
                "DO_COM": 10000.00,
                "DO_SFS": 2128.00,
                "DO_AFP": 2009.00,
                "DO_ISR": 5368.45,
                "DO_NETO": 60494.55,
                "DO_INFOTEP": 700.00,
            },
        )
        slip = self.new_payslip(self.ana, 2026, 3, inputs={"DO_INC": 10000.0})
        self.assertIn("D6", self.compute_error(slip))
        self.answer("D6", "anualizar_todo", D(2026, 1, 1))
        slip.compute_sheet()
        expected = {
            "DO_INC": 10000.00,
            "DO_SFS": 1824.00,
            "DO_ISR": 5486.65,
            "DO_NETO": 60967.35,
            "DO_INFOTEP": 600.00,
        }
        self.assertAmounts(slip, expected)
        self.answer("D6", "marginal", D(2026, 3, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, expected)
        self.assertEqual(slip.l10n_do_decision_ids.option_code, "marginal")
        self.assertEqual(slip.l10n_do_other_pay_total, 10000.0)


@tagged("post_install", "-at_install")
class TestFiguresOnPayslips(DoMonthlyCase):
    """Acceptance tests 6-11: dated figures on payslips."""

    def test_06_figures_missing_before_april_2025(self):
        """Test 6 (R11, R13, R14): March 2025 stops with one message naming both
        missing figures, their date and where to add them; the payslip computes
        once the payroll manager adds them."""
        slip = self.new_payslip(self.ana, 2025, 3)
        message = self.compute_error(slip)
        for text in (
            "DO_SMN",
            "DO_MIN_WAGE_MEDIUM",
            "01/03/2025",
            "Nómina › Configuración › Cifras legales",
        ):
            self.assertIn(text, message)
        Version = self.env["base.time.parameter.version"].with_user(self.manager)
        for code, value in (("DO_SMN", "20000.0"), ("DO_MIN_WAGE_MEDIUM", "25000.0")):
            Version.create(
                {
                    "parameter_id": self.figure(code).id,
                    "date_from": D(2025, 1, 1),
                    "value": value,
                    "l10n_do_state": "oficial",
                    "l10n_do_source": "prueba",
                }
            )
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_SFS": 1824.00, "DO_NETO": 52967.35})

    def test_07_scale_ended(self):
        """Test 7 (R8, R11): January 2028 stops naming the ISR scale; the 2027
        scale, ended on 2027-12-31, is not used."""
        message = self.compute_error(self.new_payslip(self.ana, 2028, 1))
        self.assertIn("DO_ISR_ESCALA", message)
        self.assertIn("01/01/2028", message)

    def test_08_provisional_scale_2027(self):
        """Test 8 (R8, R11, R74): Ana, March 2027, with the provisional scale of
        Ley 30-26 and the SMN past its review date; once the scale is official
        and the review dates moved, no warning. A confirmed March 2026 payslip
        keeps its ISR.

        The SMN and the minimum wage both have the review date 2027-02-26, and the
        computation reads both (test 6), so both review dates are moved here, as
        the maintainer confirmed on issue #282."""
        march_2026 = self.payslip(self.ana, 2026, 3)
        march_2026.action_payslip_done()
        slip = self.payslip(self.ana, 2027, 3)
        self.assertAmounts(slip, {"DO_ISR": 2468.10, "DO_NETO": 53985.90})
        warnings = self.checks(slip, "warning")
        w1 = warnings.filtered(lambda c: c.code == "D-W1")
        self.assertIn("Escala del ISR", w1.message)
        self.assertIn("01/01/2027", w1.message)
        self.assertIn("Ley 30-26", w1.message)
        w2 = warnings.filtered(lambda c: c.code == "D-W2")
        self.assertTrue(
            any("Salario mínimo nacional" in m for m in w2.mapped("message"))
        )
        self.version("DO_ISR_ESCALA", D(2027, 1, 1)).with_user(self.manager).write(
            {"l10n_do_state": "oficial"}
        )
        for code in ("DO_SMN", "DO_MIN_WAGE_MEDIUM"):
            self.version(code, D(2026, 2, 1)).with_user(self.manager).write(
                {"l10n_do_review_date": D(2029, 2, 26)}
            )
        slip.compute_sheet()
        self.assertFalse(self.checks(slip, "warning"))
        self.assertAmounts(march_2026, {"DO_ISR": 3486.65})

    def test_09_pending_dependants_charge(self):
        """Test 9 (R11): January 2027 with a dependant stops with D-E3 for the
        pending dependants' charge."""
        self._dependant(self.ana)
        self.answer("D5", "no", D(2026, 1, 1))
        message = self.compute_error(self.new_payslip(self.ana, 2027, 1))
        self.assertIn("DO_DEP_ADIC", message)
        self.assertIn("pendiente de publicación", message)

    def test_10_used_versions_locked(self):
        """Test 10 (R15, R16): a version used by a confirmed payslip cannot be
        edited; a new version in its period is accepted with a warning."""
        self.payslip(self.ana, 2026, 3).action_payslip_done()
        sfs = self.version("DO_SFS_EMPLEADO", D(2025, 1, 1))
        with self.assertRaisesRegex(UserError, "1 nómina"):
            sfs.with_user(self.manager).with_context(lang="es_DO").write(
                {"value": "3.05"}
            )
        version = (
            self.env["base.time.parameter.version"]
            .with_user(self.manager)
            .create(
                {
                    "parameter_id": sfs.parameter_id.id,
                    "date_from": D(2026, 3, 1),
                    "value": "3.05",
                    "l10n_do_source": "prueba",
                }
            )
        )
        self.assertEqual(version.l10n_do_affected_payslip_count, 1)

    def test_11_company_srl(self):
        """Test 11 (R9, R31): a company without an SRL rate stops naming it; a
        company version comes before a shared one with the same code."""
        self.figure("DO_SRL_RATE", self.company).version_ids.unlink()
        message = self.compute_error(self.new_payslip(self.ana, 2026, 3))
        self.assertIn("DO_SRL_RATE", message)
        self.env["base.time.parameter"].create(
            {
                "name": "Tasa SRL compartida",
                "code": "DO_SRL_RATE",
                "company_id": False,
                "type": "float",
                "l10n_do_figure": True,
                "version_ids": [
                    Command.create(
                        {
                            "date_from": D(2025, 1, 1),
                            "value": "1.30",
                            "l10n_do_source": "prueba",
                        }
                    )
                ],
            }
        )
        slip = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(slip, {"DO_SRL": 780.00})
        self._company_figure("DO_SRL_RATE", 1.10, D(2025, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_SRL": 660.00})


@tagged("post_install", "-at_install")
class TestDecisionsOnPayslips(DoMonthlyCase):
    """Acceptance tests 12 and 13."""

    def test_12_dependants(self):
        """Test 12 (R20-R22, R48, D5): one dependant from 2025-12-01."""
        self._dependant(self.ana)
        slip = self.new_payslip(self.ana, 2026, 3)
        message = self.compute_error(slip)
        self.assertIn("D5", message)
        self.assertIn("Nómina › Configuración › Decisiones legales", message)
        self.answer("D5", "no", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_DEP": 1919.78, "DO_ISR": 3486.65, "DO_NETO": 51047.57}
        )
        self.assertEqual(slip.l10n_do_dependant_count, 1)
        self.assertEqual(slip.l10n_do_dependant_charge, 1919.78)
        self.answer("D5", "si", D(2026, 3, 1), user=self.manager)
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_BASE_ISR": 54534.22, "DO_ISR": 3102.69, "DO_NETO": 51431.53}
        )
        used = slip.l10n_do_decision_ids
        self.assertEqual(
            (used.code, used.option_code, used.date_from, used.user_id),
            ("D5", "si", D(2026, 3, 1), self.manager),
        )
        self.assertIn("Contadora de prueba", used.adviser)
        self.answer("D5", "no", D(2026, 10, 1))
        october = self.payslip(self.ana, 2026, 10)
        self.assertAmounts(october, {"DO_DEP": 1970.42, "DO_NETO": 50996.93})

    def test_13_irregular_pay(self):
        """Test 13 (R21, R51, D6): Carla with an incentive of 20,000.00."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        slip = self.new_payslip(self.carla, 2026, 3, inputs={"DO_INC": 20000.0})
        self.assertIn("D6", self.compute_error(slip))
        self.answer("D6", "anualizar_todo", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_BASE_ISR": 43522.50, "DO_ISR": 1325.63, "DO_NETO": 42196.87}
        )
        self.answer("D6", "marginal", D(2026, 3, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_ISR": 0.00, "DO_NETO": 43522.50})

    def test_r13_all_missing_decisions_at_once(self):
        """R13, R21: a payslip that needs several unanswered decisions names
        all of them in one message."""
        self._dependant(self.carla)
        slip = self.new_payslip(self.carla, 2026, 3, inputs={"DO_INC": 1000.0})
        message = self.compute_error(slip)
        for code in ("D2", "D5", "D6"):
            self.assertIn(f"{code} «", message)

    def test_r25_stopped_payslips(self):
        """R25: the decisions page counts the draft payslips each unanswered
        decision stops."""
        self._dependant(self.ana)
        self.new_payslip(self.ana, 2026, 3)
        self.new_payslip(self.bruno, 2026, 3)
        decisions = self.env["l10n_do.payroll.decision"].search(
            [("code", "in", ["D5", "D6"])]
        )
        counts = {d.code: d.stopped_payslip_count for d in decisions}
        self.assertEqual(counts, {"D5": 1, "D6": 0})


@tagged("post_install", "-at_install")
class TestIsrSituations(DoMonthlyCase):
    """Acceptance tests 25-29."""

    def _agent(self, employee, kind, **values):
        return self.env["l10n_do.payroll.withholding.agent"].create(
            dict(values, employee_id=employee.id, date_from=D(2026, 1, 1), kind=kind)
        )

    def _credit(self, employee, credit_type):
        return self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": employee.id,
                "credit_type": credit_type,
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "PRUEBA-1",
            }
        )

    def test_25_single_agent(self):
        """Test 25 (R34, R50, D9): this company withholds for another employer
        paying 30,000.00; DO_OTROS_EMPL replaces that amount for one month."""
        self._agent(
            self.ana,
            "esta_empresa",
            other_employer_ids=[
                Command.create(
                    {
                        "rnc": "199000048",
                        "name": "Otro Empleador de Prueba",
                        "monthly_pay": 30000.0,
                    }
                )
            ],
        )
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D9", self.compute_error(slip))
        self.answer("D9", "tal_cual", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_BASE_ISR": 86454.00, "DO_ISR": 10196.44, "DO_NETO": 46257.56}
        )
        self.assertEqual(slip.l10n_do_other_employers_pay, 30000.0)
        self.answer("D9", "neto_tss", D(2026, 3, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_BASE_ISR": 84681.00, "DO_ISR": 9753.19, "DO_NETO": 46700.81}
        )
        slip = self.payslip(self.ana, 2026, 4, inputs={"DO_OTROS_EMPL": 10000.0})
        self.assertEqual(slip.l10n_do_other_employers_pay, 10000.0)
        self.assertAmounts(slip, {"DO_BASE_ISR": 65863.00})

    def test_26_other_agent(self):
        """Test 26 (R34, R50, R74): another employer withholds the ISR."""
        self._agent(self.ana, "otro_agente", agent_rnc="199000048")
        slip = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(slip, {"DO_ISR": 0.00, "DO_NETO": 56454.00})
        info = self.checks(slip, "info").filtered(lambda c: c.code == "D-I2")
        self.assertIn("199000048", info.message)
        self.assertEqual(slip.l10n_do_agent_rnc, "199000048")

    def test_27_balance_in_favour(self):
        """Test 27 (R35, R52): a balance in favour of 5,000.00 reduces the ISR of
        March and April; May has no credit."""
        credit = self._credit(self.ana, "saldo_favor_ir13")
        march = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(
            march,
            {
                "DO_ISR_BRUTO": 3486.65,
                "DO_CRED_IR13": 3486.65,
                "DO_ISR": 0.00,
                "DO_NETO": 56454.00,
            },
        )
        march.action_payslip_done()
        self.assertAlmostEqual(credit.balance, 1513.35, places=2)
        april = self.payslip(self.ana, 2026, 4)
        self.assertAmounts(
            april,
            {"DO_CRED_IR13": 1513.35, "DO_ISR": 1973.30, "DO_NETO": 54480.70},
        )
        self.assertEqual(april.l10n_do_credit_ir13, 1513.35)
        april.action_payslip_done()
        may = self.payslip(self.ana, 2026, 5)
        self.assertAmounts(may, {"DO_CRED_IR13": None, "DO_ISR": 3486.65})

    def test_28_education_credit(self):
        """Test 28 (R35, R52, D8): an education credit needs D8; offset, it acts
        as test 27; refunded, it is paid once outside every base."""
        self._credit(self.ana, "gastos_educativos_ir18")
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D8", self.compute_error(slip))
        self.answer("D8", "compensar", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_CRED_IR18": 3486.65, "DO_ISR": 0.00, "DO_NETO": 56454.00}
        )
        self.answer("D8", "reembolsar", D(2026, 3, 1))
        slip.compute_sheet()
        self.assertAmounts(
            slip,
            {
                "DO_CRED_IR18": None,
                "DO_ISR": 3486.65,
                "DO_REEMB": 5000.00,
                "DO_BASE_TSS": 60000.00,
                "DO_BASE_INFOTEP": 60000.00,
                "DO_BASE_ISR": 56454.00,
                "DO_NETO": 57967.35,
            },
        )
        slip.action_payslip_done()
        april = self.payslip(self.ana, 2026, 4)
        self.assertAmounts(april, {"DO_REEMB": None, "DO_NETO": 52967.35})

    def test_29_non_contributing_worker(self):
        """Test 29 (R32, R47, R74): Frank, a foreign worker who does not
        contribute: no SFS, AFP or SRL; INFOTEP and ISR are computed."""
        frank = self._employee(
            "Frank Extranjero Lima",
            60000.0,
            passport_id="X0000001",
            l10n_do_contributes=False,
        )
        slip = self.payslip(frank, 2026, 3)
        self.assertAmounts(
            slip,
            {
                "DO_SFS": 0.00,
                "DO_AFP": 0.00,
                "DO_SRL": 0.00,
                "DO_SFS_PAT": 0.00,
                "DO_AFP_PAT": 0.00,
                "DO_INFOTEP": 600.00,
                "DO_ISR": 4195.85,
                "DO_NETO": 55804.15,
            },
        )
        self.assertEqual(self.checks(slip, "info").mapped("code"), ["D-I1"])
        self.assertFalse(self.checks(slip, "error"))
        self.assertEqual(
            (slip.l10n_do_id_type, slip.l10n_do_id_number), ("pasaporte", "X0000001")
        )


@tagged("post_install", "-at_install")
class TestStructure(DoMonthlyCase):
    """R2, R4-R6, R37-R42, R56, R61, R99, R101: the structure and its items."""

    def test_r2_dominican_companies_only(self):
        """R2, D-E1: a company outside the Dominican Republic or not in DOP is
        refused; payslips of other structures are not changed."""
        slip = self.new_payslip(self.ana, 2026, 3)
        self.company.currency_id = self.env.ref("base.USD")
        message = self.compute_error(slip)
        self.assertEqual(
            message,
            "La nómina dominicana solo se calcula para empresas de República "
            "Dominicana con moneda DOP.",
        )
        with self.assertRaises(UserError):
            slip.action_payslip_done()

    def test_r2_other_structures_untouched(self):
        """R2: a payslip on another structure computes as OCA does."""
        category = self.env["hr.salary.rule.category"].create(
            {"name": "Básico", "code": "BASIC"}
        )
        rule = self.env["hr.salary.rule"].create(
            {
                "name": "Básico",
                "code": "BASIC",
                "category_id": category.id,
                "amount_select": "code",
                "amount_python_compute": "result = contract.wage",
            }
        )
        structure = self.env["hr.payroll.structure"].create(
            {"name": "Otra", "code": "OTRA", "rule_ids": [Command.link(rule.id)]}
        )
        self.ana.version_id.struct_id = structure
        self.company.currency_id = self.env.ref("base.USD")
        slip = self.payslip(self.ana, 2026, 3)
        self.assertEqual(self.amounts(slip), {"BASIC": 60000.0})
        self.assertFalse(slip.l10n_do_check_ids)

    def test_r4_schedule(self):
        """R4: "Jornada RD 44 horas": Monday to Friday 08:00-12:00 and
        13:00-17:00, Saturday 08:00-12:00."""
        calendar = self.env.ref("l10n_do_payroll.calendar_rd_44")
        self.assertEqual(calendar.name, "Jornada RD 44 horas")
        self.assertFalse(calendar.company_id, "offered to every company")
        attendances = calendar.attendance_ids.filtered(
            lambda a: a.day_period != "lunch"
        )
        hours = sum(a.hour_to - a.hour_from for a in attendances)
        self.assertEqual(hours, 44)
        saturday = attendances.filtered(lambda a: a.dayofweek == "5")
        self.assertEqual([(a.hour_from, a.hour_to) for a in saturday], [(8.0, 12.0)])
        self.assertFalse(attendances.filtered(lambda a: a.dayofweek == "6"))
        self.assertEqual(self.ana.version_id.l10n_do_weekly_hours(), 44)

    def test_r5_load_holidays(self):
        """R5: "Cargar feriados" adds the year's public holidays to the chosen
        schedules as company-wide time off, once; another year comes from a
        list the payroll manager types, with its source."""
        Holiday = self.env["l10n_do.payroll.holiday"]
        shipped = Holiday.search([("year", "=", 2026)])
        self.assertEqual(
            shipped.mapped("date"),
            [
                D(2026, 1, 1),
                D(2026, 1, 5),
                D(2026, 1, 21),
                D(2026, 1, 26),
                D(2026, 2, 27),
                D(2026, 4, 3),
                D(2026, 5, 4),
                D(2026, 6, 4),
                D(2026, 8, 16),
                D(2026, 9, 24),
                D(2026, 11, 9),
                D(2026, 12, 25),
            ],
        )
        self.assertTrue(all(shipped.mapped("source")))
        schedule = self.calendar.copy({"name": "Horario de la empresa"})
        self.manager.tz = "Europe/Madrid"
        Wizard = self.env["l10n_do.payroll.holiday.load"].with_user(self.manager)
        wizard = Wizard.create(
            {"year": 2026, "calendar_ids": [Command.set(schedule.ids)]}
        )
        wizard.action_load()
        leaves = self.env["resource.calendar.leaves"].search(
            [("calendar_id", "=", schedule.id)]
        )
        self.assertEqual(len(leaves), 12)
        self.assertFalse(leaves.resource_id, "company-wide")
        new_year = leaves.filtered(lambda leave: leave.name == "Año Nuevo")
        self.assertEqual(
            (new_year.date_from, new_year.date_to),
            (datetime(2026, 1, 1, 4, 0), datetime(2026, 1, 2, 3, 59, 59)),
            "the whole day in Santo Domingo",
        )
        Wizard.create(
            {"year": 2026, "calendar_ids": [Command.set(schedule.ids)]}
        ).action_load()
        self.assertEqual(
            self.env["resource.calendar.leaves"].search_count(
                [("calendar_id", "=", schedule.id)]
            ),
            12,
            "loading twice adds nothing",
        )
        Holiday.with_user(self.manager).create(
            {"date": D(2027, 1, 1), "name": "Año Nuevo", "source": "prueba"}
        )
        wizard = Wizard.create(
            {"year": 2027, "calendar_ids": [Command.set(schedule.ids)]}
        )
        wizard.action_load()
        self.assertEqual(
            self.env["resource.calendar.leaves"].search_count(
                [("calendar_id", "=", schedule.id)]
            ),
            13,
        )
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            Wizard.with_user(self.officer).create({"year": 2026})

    def test_r6_structure_and_items(self):
        """R6, R38, R54: the monthly structure has the pay items of R38 and its
        lines in the order of R54; the shipped rules can be changed only by
        payroll managers, and the structure can be copied."""
        template = self.env.ref("l10n_do_payroll.structure_monthly")
        structure = self.company.l10n_do_payroll_structure("monthly")
        self.assertNotEqual(structure, template, "each company has its own")
        self.assertEqual(structure.rule_ids, template.rule_ids)
        self.assertEqual(structure.name, "Nómina mensual RD")
        codes = structure.rule_ids.sorted("sequence").mapped("code")
        self.assertEqual(
            codes,
            [
                "DO_SAL",
                "DO_SAL_LM",
                "DO_COM",
                "DO_INC",
                "DO_HEX",
                "DO_VAC",
                "DO_BVAC",
                "DO_OTR",
                "DO_VIAT",
                "DO_REEMB",
                "DO_BRUTO",
                "DO_BASE_TSS",
                "DO_BASE_INFOTEP",
                "DO_SFS",
                "DO_AFP",
                "DO_DEP",
                "DO_BASE_ISR",
                "DO_ISR_BRUTO",
                "DO_CRED_IR13",
                "DO_CRED_IR18",
                "DO_ISR",
                "DO_ANT",
                "DO_DESC",
                "DO_TOTAL_DESC",
                "DO_NETO",
                "DO_SFS_PAT",
                "DO_AFP_PAT",
                "DO_SRL",
                "DO_INFOTEP",
                "DO_COSTO_PAT",
            ],
        )
        rule = structure.rule_ids.filtered(lambda r: r.code == "DO_SAL")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            rule.with_user(self.officer).write({"name": "Otro"})
        rule.with_user(self.manager).write({"sequence": rule.sequence})
        copy = structure.with_user(self.manager).copy({"name": "Copia"})
        self.assertEqual(copy.l10n_do_kind, "monthly")
        self.assertEqual(copy.rule_ids, structure.rule_ids)

    def test_r37_r38_flags(self):
        """R37, R38: the flags of each shipped pay item, as the table says."""
        expected = {
            # code: (TSS base, INFOTEP base, ISR, irregular, ordinary, TSS field)
            "DO_SAL": ("yes", "yes", "taxable", "no", "yes", "salary"),
            "DO_SAL_LM": ("yes", "yes", "taxable", "no", "yes", "salary"),
            "DO_COM": ("yes", "yes", "taxable", "no", "yes", "salary"),
            "DO_INC": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_HEX": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_VAC": ("d7", "no", "taxable", "no", "yes", "d7"),
            "DO_BVAC": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_OTR": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_VIAT": ("no", "no", "exempt", "no", "no", "exempt"),
            "DO_REEMB": ("no", "no", "outside", "no", "no", "none"),
        }
        Rule = self.env["hr.salary.rule"]
        for code, flags in expected.items():
            with self.subTest(code=code):
                rule = Rule.search([("code", "=", code), ("company_id", "=", False)])
                self.assertEqual(
                    (
                        rule.l10n_do_tss_base,
                        rule.l10n_do_infotep_base,
                        rule.l10n_do_isr,
                        rule.l10n_do_irregular,
                        rule.l10n_do_ordinary,
                        rule.l10n_do_tss_field,
                    ),
                    flags,
                )
        viat = Rule.search([("code", "=", "DO_VIAT"), ("company_id", "=", False)])
        self.assertEqual(viat.l10n_do_exempt_code, "02")
        for code in ("DO_ANT", "DO_DESC"):
            rule = Rule.search([("code", "=", code), ("company_id", "=", False)])
            self.assertEqual(rule.category_id.code, "DO_DED")

    def test_r38_exempt_items(self):
        """R38, R49, R98: travel allowances are exempt: outside the bases and the
        ISR base, stored by their TSS code."""
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_VIAT": 5000.0})
        self.assertAmounts(
            slip,
            {
                "DO_VIAT": 5000.00,
                "DO_BRUTO": 65000.00,
                "DO_BASE_TSS": 60000.00,
                "DO_BASE_ISR": 56454.00,
                "DO_ISR": 3486.65,
                "DO_NETO": 57967.35,
            },
        )
        self.assertEqual(slip.l10n_do_exempt_income, {"02": 5000.0})

    def test_r41_pay_item_needs_flags(self):
        """R41: a company's pay item cannot go into a Dominican structure until
        every flag is set."""
        earnings = self.env.ref("l10n_do_payroll.category_earnings")
        rule = self.env["hr.salary.rule"].create(
            {
                "name": "Prima de prueba",
                "code": "PRIMA",
                "category_id": earnings.id,
                "amount_select": "fix",
                "amount_fix": 100.0,
            }
        )
        structure = self.company.l10n_do_payroll_structure("monthly")
        with self.assertRaises(ValidationError) as error:
            structure.rule_ids = [Command.link(rule.id)]
        self.assertIn("PRIMA", str(error.exception))
        rule.write(
            {
                "l10n_do_tss_base": "no",
                "l10n_do_infotep_base": "no",
                "l10n_do_isr": "taxable",
                "l10n_do_irregular": "yes",
                "l10n_do_ordinary": "no",
            }
        )
        with self.assertRaises(ValidationError) as error:
            structure.rule_ids = [Command.link(rule.id)]
        self.assertIn("PRIMA", str(error.exception))
        rule.l10n_do_tss_field = "other"
        structure.rule_ids = [Command.link(rule.id)]
        with self.assertRaises(ValidationError) as error:
            rule.l10n_do_isr = False
        self.assertIn("PRIMA", str(error.exception))

    def test_r42_unknown_input_refused(self):
        """R42: a typed input whose code is not in the structure is refused,
        naming the code. The code is one that no module defines, so that the
        test holds whatever modules are installed (issue #347)."""
        slip = self.new_payslip(self.ana, 2026, 3, inputs={"DO_NO_DEFINIDO": 1000.0})
        self.assertIn("DO_NO_DEFINIDO", self.compute_error(slip))

    def test_r56_monthly_only(self):
        """R56: the monthly structure refuses other pay schedules and periods that
        are not a calendar month."""
        slip = self.new_payslip(self.ana, 2026, 3)
        slip.date_to = D(2026, 3, 15)
        self.compute_error(slip)
        self.ana.version_id.schedule_pay = "bi-weekly"
        self.compute_error(self.new_payslip(self.ana, 2026, 4))

    def test_r61_part_of_month_not_silent(self):
        """R61, R21: a version that covers only part of the month needs D1, and
        is then prorated (128 of 192 hours to 2026-03-20), never paid whole."""
        self.ana.version_id.contract_date_end = D(2026, 3, 20)
        slip = self.new_payslip(self.ana, 2026, 3)
        self.assertIn("D1", self.compute_error(slip))
        self.answer("D1", "horas", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_SAL": 40000.00})

    def test_r68_rule_order_net(self):
        """R53: net = earnings - SFS - AFP - dependants - ISR - other
        deductions."""
        slip = self.payslip(
            self.ana, 2026, 3, inputs={"DO_ANT": 1000.0, "DO_DESC": 500.0}
        )
        self.assertAmounts(
            slip,
            {
                "DO_ANT": 1000.00,
                "DO_DESC": 500.00,
                "DO_TOTAL_DESC": 8532.65,
                "DO_NETO": 51467.35,
            },
        )

    def test_r99_ordinary_salary(self):
        """R99: the sum of confirmed lines flagged as ordinary salary in a date
        range."""
        self.answer("D6", "anualizar_todo", D(2026, 1, 1))
        self.payslip(self.ana, 2026, 3, inputs={"DO_COM": 1000.0}).action_payslip_done()
        self.payslip(self.ana, 2026, 4, inputs={"DO_INC": 1000.0})
        Payslip = self.env["hr.payslip"]
        self.assertEqual(
            Payslip.l10n_do_ordinary_salary(self.ana, D(2026, 1, 1), D(2026, 12, 31)),
            61000.0,
        )
        self.assertEqual(
            Payslip.l10n_do_ordinary_salary(self.ana, D(2026, 4, 1), D(2026, 12, 31)),
            0.0,
        )

    def test_r105_spanish_lines(self):
        """R105: the payslip lines read in Spanish."""
        slip = self.payslip(self.ana, 2026, 3)
        names = {
            line.code: line.with_context(lang="es_DO").salary_rule_id.name
            for line in slip.line_ids
        }
        self.assertEqual(names["DO_SAL"], "Salario")
        self.assertEqual(names["DO_BRUTO"], "Total devengado")
        self.assertEqual(names["DO_BASE_ISR"], "Base ISR del mes")
        self.assertEqual(names["DO_NETO"], "Neto a pagar")
        self.assertEqual(names["DO_COSTO_PAT"], "Costo patronal")
