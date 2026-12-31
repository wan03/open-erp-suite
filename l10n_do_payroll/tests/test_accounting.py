# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section K of specs/l10n_do_payroll.md: accounting (R82-R87), with the
acceptance tests 33 (balances), 36 and 37; every payslip's entry balances to
the cent; and each company's own payslip numbering."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import D, DoPayrollCase
from .test_checks import DoCorrectionsCase
from .test_fortnightly import DoFortnightCase
from .test_monthly import EXAMPLE_A, DoMonthlyCase
from .test_partial import DoPartialCase

# Appendix C: rule -> (debit account, credit account).
APPENDIX_C = {
    "DO_SAL": ("61010100", None),
    "DO_COM": ("61010600", None),
    "DO_INC": ("61011200", None),
    "DO_OTR": ("61011200", None),
    "DO_HEX": ("61011300", None),
    "DO_VAC": ("61010400", None),
    "DO_BVAC": ("61010400", None),
    "DO_VIAT": ("61010900", None),
    "DO_REEMB": ("21030401", None),
    "DO_ANT": (None, "61011500"),
    "DO_DESC": (None, "21030309"),
    "DO_SFS": (None, "21030402"),
    "DO_AFP": (None, "21030403"),
    "DO_DEP": (None, "21030402"),
    "DO_ISR": (None, "21030401"),
    "DO_SFS_PAT": ("61010104", "21020700"),
    "DO_AFP_PAT": ("61010102", "21020800"),
    "DO_SRL": ("61010103", "21020900"),
    "DO_INFOTEP": ("61010205", "21021000"),
    "DO_NETO": (None, "21010600"),
}

# Test 36: (account, debit, credit, partner, analytic).
ENTRY_36 = [
    ("21010600", 0.0, 52967.35, "ana", ""),
    ("21020700", 0.0, 4254.00, "tss", ""),
    ("21020800", 0.0, 4260.00, "tss", ""),
    ("21020900", 0.0, 660.00, "tss", ""),
    ("21021000", 0.0, 600.00, "tss", ""),
    ("21030401", 0.0, 3486.65, "dgii", ""),
    ("21030402", 0.0, 1824.00, "tss", ""),
    ("21030403", 0.0, 1722.00, "tss", ""),
    ("61010100", 60000.00, 0.0, "", "Ventas"),
    ("61010102", 4260.00, 0.0, "", "Ventas"),
    ("61010103", 660.00, 0.0, "", "Ventas"),
    ("61010104", 4254.00, 0.0, "", "Ventas"),
    ("61010205", 600.00, 0.0, "", "Ventas"),
]

# Test 37: one entry for the run of Ana and Bruno.
ENTRY_37 = [
    ("21010600", 0.0, 52967.35, "ana", ""),
    ("21010600", 0.0, 224664.72, "bruno", ""),
    ("21020700", 0.0, 20719.11, "tss", ""),
    ("21020800", 0.0, 25560.00, "tss", ""),
    ("21020900", 0.0, 1681.81, "tss", ""),
    ("21021000", 0.0, 3600.00, "tss", ""),
    ("21030401", 0.0, 63152.14, "dgii", ""),
    ("21030402", 0.0, 8883.79, "tss", ""),
    ("21030403", 0.0, 10332.00, "tss", ""),
    ("61010100", 60000.00, 0.0, "", "Ventas"),
    ("61010100", 300000.00, 0.0, "", "Administración"),
    ("61010102", 4260.00, 0.0, "", "Ventas"),
    ("61010102", 21300.00, 0.0, "", "Administración"),
    ("61010103", 660.00, 0.0, "", "Ventas"),
    ("61010103", 1021.81, 0.0, "", "Administración"),
    ("61010104", 4254.00, 0.0, "", "Ventas"),
    ("61010104", 16465.11, 0.0, "", "Administración"),
    ("61010205", 600.00, 0.0, "", "Ventas"),
    ("61010205", 3000.00, 0.0, "", "Administración"),
]

D_E7 = (
    "La regla «INFOTEP» no tiene cuenta contable: falta la cuenta 21021000 en el "
    "plan de la empresa."
)


class DoEntriesMixin:
    """Reading and checking payslip entries."""

    @classmethod
    def _carla_exception(cls):
        """Carla's wage is below the minimum of 2026 (D-C5, R71): with an
        exception reason her payslips can be confirmed."""
        cls.carla.version_id.l10n_do_min_wage_exception = "Contrato de aprendizaje"

    def partner_token(self, partner):
        names = {
            self.company.l10n_do_tss_partner_id: "tss",
            self.company.l10n_do_dgii_partner_id: "dgii",
            self.ana.work_contact_id: "ana",
            self.bruno.work_contact_id: "bruno",
        }
        return names.get(partner, partner.name or "")

    def rows(self, move):
        """The entry's lines as (account, debit, credit, partner, analytic),
        sorted."""
        Analytic = self.env["account.analytic.account"]
        rows = []
        for line in move.line_ids:
            analytic = ", ".join(
                sorted(
                    Analytic.browse(int(key)).name
                    for key in (line.analytic_distribution or {})
                )
            )
            rows.append(
                (
                    line.account_id.code,
                    round(line.debit, 2),
                    round(line.credit, 2),
                    self.partner_token(line.partner_id),
                    analytic,
                )
            )
        return sorted(rows)

    def assertBalanced(self, slip):
        """The payslip's entry is posted and balances to the cent; its debits are
        the earnings plus the employer contributions (Appendix C)."""
        move = slip.move_id
        self.assertTrue(move, f"{slip.number} posts an entry")
        self.assertEqual(move.state, "posted")
        debit = round(sum(move.line_ids.mapped("debit")), 2)
        credit = round(sum(move.line_ids.mapped("credit")), 2)
        self.assertEqual(debit, credit, f"{slip.number} balances to the cent")
        totals = self.amounts(slip)
        expected = round(totals.get("DO_BRUTO", 0.0) + totals["DO_COSTO_PAT"], 2)
        self.assertEqual(debit, expected)
        return move

    def confirm_balanced(self, slip):
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        return self.assertBalanced(slip)


class DoAccountingCase(DoEntriesMixin, DoMonthlyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._analytic_departments()
        cls._carla_exception()


@tagged("post_install", "-at_install")
class TestAccounting(DoAccountingCase):
    """Acceptance tests 36 and 37 (R82-R86)."""

    def test_36_entry_of_a_payslip(self):
        """Test 36 (R82-R85): Ana's March 2026 payslip posts one entry with the
        accounts of Appendix C, the partner each rule names and the analytic
        account on expense lines only; no label shows the wage."""
        slip = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(slip, EXAMPLE_A)
        move = self.confirm_balanced(slip)
        self.assertEqual(move.ref, slip.number)
        self.assertEqual(move.journal_id, self.journal)
        self.assertEqual(self.rows(move), ENTRY_36)
        self.assertEqual(round(sum(move.line_ids.mapped("debit")), 2), 69774.00)
        analytic_lines = self.env["account.analytic.line"].search(
            [("auto_account_id", "=", self.analytic_ventas.id)]
        )
        self.assertEqual(round(sum(analytic_lines.mapped("amount")), 2), -69774.00)
        self.assertEqual(
            set(analytic_lines.move_line_id.account_id.mapped("internal_group")),
            {"expense"},
            "no analytic line comes from a liability",
        )
        for text in [move.ref or "", str(move.narration or "")] + move.line_ids.mapped(
            "name"
        ):
            for wage in ("60,000", "60000", "60.000"):
                self.assertNotIn(wage, text or "")

    def test_r82_accounts_of_appendix_c(self):
        """R82: the company's payroll setup gives each shipped rule the accounts
        of Appendix C from its l10n_do chart."""
        self.env["l10n_do.payroll.setup"].with_user(self.manager).action_open()
        Rule = self.env["hr.salary.rule"].with_company(self.company)
        for code, (debit, credit) in APPENDIX_C.items():
            with self.subTest(rule=code):
                rule = Rule.search([("code", "=", code), ("company_id", "=", False)])
                self.assertEqual(rule.account_debit.code or None, debit)
                self.assertEqual(rule.account_credit.code or None, credit)

    def test_r82_company_changes_an_account(self):
        """R82: a company's own account for a rule stays and is used; the
        setup page flags the salary advance's placeholder account until the
        company changes it."""
        setup = self.env["l10n_do.payroll.setup"].with_user(self.manager)
        page = setup.browse(setup.action_open()["res_id"])
        self.assertIn("DO_ANT", page.accounts_to_review)
        advances = self.env["account.account"].create(
            {
                "name": "Anticipos a empleados",
                "code": "11039901",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_ids": [Command.set(self.company.ids)],
            }
        )
        rule = self.env.ref("l10n_do_payroll.rule_do_ant").with_company(self.company)
        rule.account_credit = advances
        page = setup.browse(setup.action_open()["res_id"])
        self.assertNotIn("DO_ANT", page.accounts_to_review or "")
        self.assertEqual(rule.account_credit, advances)
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_ANT": 1000.0})
        move = self.confirm_balanced(slip)
        line = move.line_ids.filtered(lambda x: x.account_id == advances)
        self.assertEqual((line.debit, line.credit), (0.0, 1000.0))
        self.assertEqual(rule.account_credit, advances)

    def test_r82_missing_account(self):
        """R82, D-E7: a rule with no account, on a company whose chart lacks the
        code, stops the confirmation, naming the rule and the code."""
        infotep = self._account("21021000")
        infotep.code = "21021099"
        rule = self.env.ref("l10n_do_payroll.rule_do_infotep").with_company(
            self.company
        )
        rule.write({"account_debit": False, "account_credit": False})
        slip = self.payslip(self.ana, 2026, 3)
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").action_payslip_done()
        self.assertIn(D_E7, str(error.exception))
        self.assertEqual(slip.state, "verify")
        self.assertFalse(slip.move_id)

    def test_r84_analytic_sources(self):
        """R84: the version's analytic account comes first, then the
        department's, then the rule's; never on liabilities."""
        plan = self.analytic_ventas.plan_id
        Analytic = self.env["account.analytic.account"]
        project = Analytic.create({"name": "Proyecto", "plan_id": plan.id})
        by_rule = Analytic.create({"name": "Por regla", "plan_id": plan.id})
        self.env.ref("l10n_do_payroll.rule_do_sal").analytic_account_id = by_rule
        self.ana.version_id.analytic_account_id = project
        move = self.confirm_balanced(self.payslip(self.ana, 2026, 3))
        expense = move.line_ids.filtered(
            lambda x: x.account_id.internal_group == "expense"
        )
        self.assertEqual({row[4] for row in self.rows(move)} - {""}, {"Proyecto"})
        self.assertEqual(len(expense), 5)
        self.assertFalse(
            any((move.line_ids - expense).mapped("analytic_distribution"))
        )
        # Without a version or department account, the rule's applies.
        nobody = self._employee("Nadia Sin Departamento", 60000.0, "99900000102")
        move = self.confirm_balanced(self.payslip(nobody, 2026, 3))
        salary = move.line_ids.filtered(lambda x: x.account_id.code == "61010100")
        self.assertEqual(salary.analytic_distribution, {str(by_rule.id): 100})
        others = move.line_ids - salary
        self.assertFalse(any(others.mapped("analytic_distribution")))

    def test_r83_partners_of_the_rules(self):
        """R83: dependants' charge to TSS, an education refund debits the ISR
        withheld with DGII as partner, other deductions without partner."""
        self.answer("D5", "no", D(2026, 1, 1))
        self.answer("D8", "reembolsar", D(2026, 1, 1))
        self._dependant(self.ana)
        self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": self.ana.id,
                "credit_type": "gastos_educativos_ir18",
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "PRUEBA-1",
            }
        )
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_DESC": 500.0})
        rows = self.rows(self.confirm_balanced(slip))
        self.assertIn(("21030402", 0.0, 1919.78, "tss", ""), rows)
        self.assertIn(("21030401", 5000.0, 0.0, "dgii", ""), rows)
        self.assertIn(("21030309", 0.0, 500.0, "", ""), rows)

    def test_37_one_entry_per_run(self):
        """Test 37 (R86, R90): with one entry per pay run, confirming the run of
        Ana and Bruno posts one entry, dated the run's end, grouped by account,
        partner and analytic account, with net pay per employee."""
        self.company.l10n_do_payroll_posting = "run"
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3, compute=False)
        bruno = self.payslip(self.bruno, 2026, 3, compute=False)
        (ana | bruno).payslip_run_id = run
        run.action_l10n_do_confirm()
        self.assertEqual((ana.state, bruno.state), ("done", "done"))
        move = ana.move_id
        self.assertTrue(move)
        self.assertEqual(bruno.move_id, move, "one entry for the run")
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.date, D(2026, 3, 31))
        self.assertEqual(move.ref, "Nómina marzo 2026")
        self.assertEqual(self.rows(move), ENTRY_37)
        self.assertEqual(round(sum(move.line_ids.mapped("debit")), 2), 411560.92)
        self.assertEqual(round(sum(move.line_ids.mapped("credit")), 2), 411560.92)
        Line = self.env["account.analytic.line"]
        for analytic, amount in (
            (self.analytic_ventas, -69774.00),
            (self.analytic_administracion, -341786.92),
        ):
            lines = Line.search([("auto_account_id", "=", analytic.id)])
            self.assertEqual(round(sum(lines.mapped("amount")), 2), amount)
        # R90: the accountant reads the entry.
        entry = move.with_user(self.accountant)
        self.assertEqual(entry.ref, "Nómina marzo 2026")
        self.assertEqual(len(entry.line_ids), len(ENTRY_37))

        # A refund always posts its own entry (R86) ...
        refund = (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip", active_id=ana.id)
            .create({"reason": "Prueba"})
        )
        refund.action_reverse()
        refund = ana.refunded_id
        self.assertNotEqual(refund.move_id, move)
        self.assertBalanced(refund)
        self.assertIn(("21010600", 52967.35, 0.0, "ana", ""), self.rows(refund.move_id))
        # ... and a payslip of a run entry cannot be cancelled, which would
        # delete its colleagues' entry.
        self.env["ir.config_parameter"].sudo().set_param(
            "payroll.allow_cancel_payslips", True
        )
        with self.assertRaises(UserError):
            bruno.action_payslip_cancel()
        self.assertEqual(bruno.move_id, move)

    def test_r86_run_confirmed_in_two_steps(self):
        """R86: payslips of a run confirmed after the run's first entry go into
        a second entry of the run when it is confirmed again."""
        self.company.l10n_do_payroll_posting = "run"
        self.answer("D2", "ninguno", D(2026, 1, 1))
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3)
        carla = self.payslip(self.carla, 2026, 3, inputs={"DO_ANT": 30000.0})
        (ana | carla).payslip_run_id = run
        run.action_l10n_do_confirm()
        self.assertEqual((ana.state, carla.state), ("done", "verify"))
        self.assertTrue(ana.move_id)
        self.assertFalse(carla.move_id)
        carla.input_line_ids.filtered(lambda i: i.code == "DO_ANT").amount = 1000.0
        run.action_l10n_do_confirm()
        self.assertEqual(carla.state, "done")
        self.assertTrue(carla.move_id)
        self.assertNotEqual(carla.move_id, ana.move_id)
        self.assertBalanced(carla)

    def test_r92_officer_confirms(self):
        """Test 41 (R92): the payroll officer computes and confirms Ana's
        payslip; its entry is posted although the officer has no accounting
        rights."""
        self._officer_manages_ventas()
        slip = self.payslip(self.ana, 2026, 3, user=self.officer)
        slip.with_user(self.officer).action_payslip_done()
        self.assertEqual(slip.state, "done")
        self.assertEqual(self.rows(self.assertBalanced(slip)), ENTRY_36)


@tagged("post_install", "-at_install")
class TestBalancedMonthly(DoAccountingCase):
    """Every payslip's entry balances to the cent: the worked examples of
    tests 1-5, 12, 13 and 25-29."""

    def test_examples_a_b_c(self):
        """Tests 1-4."""
        self.answer("D2", "ninguno", D(2025, 1, 1))
        for employee, year, month in (
            (self.ana, 2026, 3),
            (self.bruno, 2026, 3),
            (self.bruno, 2025, 5),
            (self.carla, 2026, 3),
            (self.dario, 2026, 3),
            (self.dario, 2027, 3),
        ):
            with self.subTest(employee=employee.name, year=year, month=month):
                self.confirm_balanced(self.payslip(employee, year, month))

    def test_05_commission_and_incentive(self):
        """Test 5."""
        self.answer("D6", "anualizar_todo", D(2026, 1, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 3, {"DO_COM": 10000.0}))
        self.confirm_balanced(self.payslip(self.ana, 2026, 4, {"DO_INC": 10000.0}))
        self.answer("D6", "marginal", D(2026, 5, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 5, {"DO_INC": 10000.0}))

    def test_12_13_decisions(self):
        """Tests 12 and 13."""
        self._dependant(self.ana)
        self.answer("D5", "no", D(2026, 1, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 3))
        self.answer("D5", "si", D(2026, 4, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 4))
        self.answer("D5", "no", D(2026, 10, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 10))
        self.answer("D2", "ninguno", D(2026, 1, 1))
        self.answer("D6", "anualizar_todo", D(2026, 1, 1))
        self.confirm_balanced(self.payslip(self.carla, 2026, 3, {"DO_INC": 20000.0}))
        self.answer("D6", "marginal", D(2026, 4, 1))
        self.confirm_balanced(self.payslip(self.carla, 2026, 4, {"DO_INC": 20000.0}))

    def test_25_26_agents(self):
        """Tests 25 and 26."""
        Agent = self.env["l10n_do.payroll.withholding.agent"]
        Agent.create(
            {
                "employee_id": self.ana.id,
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
        self.answer("D9", "tal_cual", D(2026, 1, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 3))
        self.answer("D9", "neto_tss", D(2026, 4, 1))
        self.confirm_balanced(self.payslip(self.ana, 2026, 4))
        Agent.create(
            {
                "employee_id": self.dario.id,
                "date_from": D(2026, 1, 1),
                "kind": "otro_agente",
                "agent_rnc": "199000048",
            }
        )
        self.confirm_balanced(self.payslip(self.dario, 2026, 3))

    def test_27_28_credits(self):
        """Tests 27 and 28."""
        Credit = self.env["l10n_do.payroll.isr.credit"]
        for employee, kind in (
            (self.ana, "saldo_favor_ir13"),
            (self.bruno, "gastos_educativos_ir18"),
            (self.dario, "gastos_educativos_ir18"),
        ):
            Credit.create(
                {
                    "employee_id": employee.id,
                    "credit_type": kind,
                    "amount": 5000.0,
                    "date_notified": D(2026, 3, 5),
                    "dgii_reference": "PRUEBA-1",
                }
            )
        self.answer("D8", "compensar", D(2026, 1, 1))
        for month in (3, 4, 5):
            self.confirm_balanced(self.payslip(self.ana, 2026, month))
        self.confirm_balanced(self.payslip(self.bruno, 2026, 3))
        self.answer("D8", "reembolsar", D(2026, 3, 1), company=self.company)
        slip = self.payslip(self.dario, 2026, 3)
        self.assertAmounts(slip, {"DO_REEMB": 5000.0})
        rows = self.rows(self.confirm_balanced(slip))
        self.assertIn(("21030401", 5000.0, 0.0, "dgii", ""), rows)

    def test_29_non_contributing(self):
        """Test 29."""
        frank = self._employee(
            "Frank Extranjero Lima",
            60000.0,
            passport_id="X0000001",
            l10n_do_contributes=False,
        )
        self.confirm_balanced(self.payslip(frank, 2026, 3))


@tagged("post_install", "-at_install")
class TestBalancedPartial(DoEntriesMixin, DoPartialCase):
    """Every payslip's entry balances to the cent: tests 18-24."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._analytic_departments()
        cls._carla_exception()

    def test_18_to_20(self):
        """Tests 18-20: hire, exit and salary change, with each D1 answer."""
        self.use("D2", "siempre")
        self.carla.version_id.write(
            {"date_version": D(2026, 3, 16), "contract_date_start": D(2026, 3, 16)}
        )
        self.dario.version_id.contract_date_end = D(2026, 6, 12)
        self.ana.create_version({"date_version": D(2026, 3, 16), "wage": 66000.0})
        for option in ("horas", "dias_2383", "dias_calendario"):
            with self.subTest(option=option):
                self.use("D1", option)
                slip = self.payslip(self.ana, 2026, 3)
                self.confirm_balanced(slip)
                self.env["l10n_do.payroll.payslip.reverse"].with_context(
                    active_model="hr.payslip", active_id=slip.id
                ).create({"reason": "Otra opción"}).action_reverse()
                self.assertBalanced(slip.refunded_id)
        self.confirm_balanced(self.payslip(self.carla, 2026, 3))
        self.confirm_balanced(self.payslip(self.dario, 2026, 6))

    def test_21_to_24(self):
        """Tests 21-24: unpaid, sick and maternity leave, part time."""
        self.use("D1", "horas")
        self.use("D2", "siempre")
        self.use("D3", "tres_dias")
        self.use("D4", "mitad")
        self.leave(self.ana, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        self.leave(self.dario, "leave_type_sick", D(2026, 3, 9), D(2026, 3, 13))
        self.leave(self.maria, "leave_type_maternity", D(2026, 4, 1), D(2026, 4, 30))
        self.confirm_balanced(self.payslip(self.ana, 2026, 3))
        self.confirm_balanced(self.payslip(self.dario, 2026, 3))
        self.confirm_balanced(self.payslip(self.maria, 2026, 4))
        self.confirm_balanced(self.payslip(self.pedro, 2026, 3))


@tagged("post_install", "-at_install")
class TestBalancedFortnights(DoEntriesMixin, DoFortnightCase):
    """Every payslip's entry balances to the cent: a fortnight pair (test 14),
    whose two entries add up, account by account, to test 36's."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._analytic_departments()

    def test_14_fortnight_pair(self):
        self.use("D10", "proporcional")
        self.ana.create_version(
            {
                "date_version": D(2026, 1, 1),
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )
        first = self.fortnight(self.ana, 2026, 3, 1)
        self.confirm_balanced(first)
        second = self.fortnight(self.ana, 2026, 3, 2)
        self.confirm_balanced(second)
        summed = {}
        for line in (first.move_id | second.move_id).line_ids:
            key = (line.account_id.code, self.partner_token(line.partner_id))
            summed[key] = round(summed.get(key, 0.0) + line.balance, 2)
        expected = {
            (account, partner): round(debit - credit, 2)
            for account, debit, credit, partner, _analytic in ENTRY_36
        }
        self.assertEqual(summed, expected)


@tagged("post_install", "-at_install")
class TestBalancedCorrection(DoEntriesMixin, DoCorrectionsCase):
    """Every payslip's entry balances to the cent: a refund and its corrected
    payslip (test 33)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._analytic_departments()

    def test_33_refund_and_correction(self):
        slip = self.confirmed_with_wrong_wage()
        original = self.assertBalanced(slip)
        self.pay(slip)
        refund = self.reverse(slip)
        mirror = self.assertBalanced(refund)
        self.assertEqual(
            sorted((x.account_id.code, x.debit, x.credit) for x in original.line_ids),
            sorted((x.account_id.code, x.credit, x.debit) for x in mirror.line_ids),
            "the refund's entry is the mirror of the original's",
        )
        self.ana.version_id.wage = 60000.0
        action = slip.action_l10n_do_create_correction()
        corrected = self.env["hr.payslip"].browse(action["res_id"])
        corrected.compute_sheet()
        self.assertEqual(self.rows(self.confirm_balanced(corrected)), ENTRY_36)
        self.assertEqual(self.balance("21010600"), -7776.35)


@tagged("post_install", "-at_install")
class TestNumbering(DoPayrollCase):
    """Each company that uses the Dominican payroll numbers its payslips with
    its own sequence, made when its payroll is set up; existing sequences are
    left alone (issue #293, from #282)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._setup_people()

    def sequences(self, company):
        return self.env["ir.sequence"].search(
            [("code", "=", "salary.slip"), ("company_id", "=", company.id)]
        )

    def test_company_gets_its_numbering(self):
        main = self.env.ref("payroll.seq_salary_slip")
        before = main.number_next_actual
        self.assertEqual(len(self.sequences(self.company)), 1)
        slip = self.payslip(self.ana, 2026, 3)
        self.assertTrue(slip.number)
        self.assertEqual(main.number_next_actual, before, "not the other company's")
        # Another payslip of the company takes the next number.
        other = self.payslip(self.bruno, 2026, 3)
        self.assertTrue(other.number)
        self.assertNotEqual(other.number, slip.number)

    def test_setup_page_numbering_and_existing_sequence(self):
        Company = self.env["res.company"]
        common = {
            "country_id": self.env.ref("base.do").id,
            "currency_id": self.env.ref("base.DOP").id,
        }
        own = Company.create(dict(common, name="Empresa con secuencia"))
        bare = Company.create(dict(common, name="Empresa sin secuencia"))
        for company in (own, bare):
            self.env["account.journal"].create(
                {
                    "name": "Banco de prueba",
                    "code": "BNP",
                    "type": "bank",
                    "company_id": company.id,
                }
            )
        existing = self.env["ir.sequence"].create(
            {
                "name": "Volantes propios",
                "code": "salary.slip",
                "prefix": "PROPIA/",
                "padding": 4,
                "company_id": own.id,
            }
        )
        self.env.user.company_ids |= own | bare
        for company in (own, bare):
            self.env["l10n_do.payroll.setup"].with_company(company).action_open()
        self.assertEqual(self.sequences(own), existing, "left alone")
        self.assertEqual(existing.prefix, "PROPIA/")
        self.assertEqual(len(self.sequences(bare)), 1)
        Sequence = self.env["ir.sequence"]
        self.assertTrue(
            Sequence.with_company(own).next_by_code("salary.slip").startswith("PROPIA/")
        )
        self.assertTrue(Sequence.with_company(bare).next_by_code("salary.slip"))
