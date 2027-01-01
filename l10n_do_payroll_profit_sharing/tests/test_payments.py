# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Paying profit sharing through the payroll (R66-R69 of
specs/l10n_do_payroll_filings.md), acceptance tests 30, 31 and 33."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import ProfitSharingCase

EMPLOYER = ("DO_SFS_PAT", "DO_AFP_PAT", "DO_SRL", "DO_INFOTEP")


@tagged("post_install", "-at_install")
class TestPayments(ProfitSharingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._gabriela()
        cls.company.l10n_do_payroll_journal_id = cls.journal

    def confirmed_run(self, **values):
        run = self.new_run(**values)
        run.with_user(self.manager).action_confirm()
        return run

    def pay(self, run):
        run.with_user(self.manager).action_create_payments()
        return run

    def slip_of(self, run, employee):
        return self.line_of(run, employee).payslip_id

    @staticmethod
    def input_of(slip, code):
        lines = slip.input_line_ids.filtered(lambda i: i.code == code)
        return sum(lines.mapped("amount"))

    def test_30_paid_with_the_month(self):
        """Test 30 (R65-R67): Crear pagos puts the share as input DO_BONIF on
        the April 2027 payslip (an existing draft, or a new one); the bonus
        is outside the TSS base, pays the INFOTEP 0.5 % and the ISR of D6."""
        self.answers(DP1="salario_vigente")
        run = self.confirmed_run()
        ana_slip = self.payslip(self.ana, 2027, 4, compute=False)
        self.pay(run)
        self.assertEqual(self.slip_of(run, self.ana), ana_slip)
        gabriela_slip = self.slip_of(run, self.gabriela)
        self.assertEqual(run.payslip_ids, ana_slip | gabriela_slip)
        self.assertEqual(
            (
                gabriela_slip.state,
                gabriela_slip.date_from,
                gabriela_slip.date_to,
                gabriela_slip.struct_id.l10n_do_kind,
            ),
            ("draft", D(2027, 4, 1), D(2027, 4, 30), "monthly"),
        )
        self.assertAlmostEqual(self.input_of(ana_slip, "DO_BONIF"), 113302.56, 2)
        self.assertAlmostEqual(self.input_of(gabriela_slip, "DO_BONIF"), 75535.04, 2)
        # A second click does not pay twice.
        self.pay(run)
        self.assertAlmostEqual(self.input_of(ana_slip, "DO_BONIF"), 113302.56, 2)
        self.assertEqual(run.payslip_ids, ana_slip | gabriela_slip)

        (ana_slip | gabriela_slip).compute_sheet()
        self.assertAmounts(
            ana_slip,
            {
                "DO_BONIF": 113302.56,
                "DO_SFS": 1824.00,
                "DO_AFP": 1722.00,
                "DO_INFOTEP_BONIF": 566.51,
                "DO_ISR": 29793.31,
                "DO_NETO": 139396.74,
            },
        )
        self.assertAmounts(
            gabriela_slip,
            {"DO_INFOTEP_BONIF": 377.68, "DO_ISR": 13294.68, "DO_NETO": 90089.68},
        )
        # The warnings of the payroll for the 2027 provisional scale.
        self.assertIn("D-W1", ana_slip.l10n_do_check_ids.mapped("code"))

        self._record_answer("D6", "marginal", D(2027, 1, 1))
        (ana_slip | gabriela_slip).compute_sheet()
        self.assertAmounts(ana_slip, {"DO_ISR": 24751.01, "DO_NETO": 144439.04})
        self.assertAmounts(gabriela_slip, {"DO_ISR": 0.0, "DO_NETO": 103384.36})

        ana_slip.action_payslip_done()
        self.assertEqual(run.state, "confirmed")
        gabriela_slip.action_payslip_done()
        self.assertEqual(run.state, "paid")

    def test_r69_accounts(self):
        """R69: DO_BONIF debits 61010800 and DO_INFOTEP_BONIF credits 21030404
        with the TSS partner."""
        self.answers(DP1="salario_vigente")
        run = self.pay(self.confirmed_run())
        slip = self.slip_of(run, self.ana)
        slip.action_payslip_done()
        lines = slip.move_id.line_ids
        bonus = lines.filtered(lambda x: x.account_id.code == "61010800")
        self.assertAlmostEqual(bonus.debit, 113302.56, 2)
        infotep = lines.filtered(lambda x: x.account_id.code == "21030404")
        self.assertAlmostEqual(infotep.credit, 566.51, 2)
        self.assertEqual(infotep.partner_id, self.company.l10n_do_tss_partner_id)

    def test_31_leaver_bonus_payslip(self):
        """Test 31 (R66, R68): a worker who left gets a payslip of the
        structure «Pago de participación RD» for the payment month, on their
        last indefinite version: the bonus, the INFOTEP 0.5 %, the ISR and the
        net pay, and no contribution."""
        self._hugo()
        self._irene()
        self._jorge()
        self.answers(DP1="salario_vigente")
        self.confirm_months(self.hugo, 2026, range(1, 7))
        self.confirm_months(self.irene, 2026, range(7, 13))
        run = self.pay(self.confirmed_run(profit=1500000.0))
        slip = self.slip_of(run, self.hugo)
        self.assertEqual(
            (
                slip.struct_id.name,
                slip.struct_id.l10n_do_kind,
                slip.struct_id.company_id,
                slip.date_from,
                slip.date_to,
                slip.contract_id,
                slip.state,
            ),
            (
                "Pago de participación RD",
                "bonus",
                self.company,
                D(2027, 4, 1),
                D(2027, 4, 30),
                self.hugo.version_id,
                "draft",
            ),
        )
        self.assertEqual(len(run.payslip_ids), 4)
        expected = {
            "DO_BONIF": 30405.41,
            "DO_INFOTEP_BONIF": 152.03,
            "DO_ISR": 0.0,
            "DO_NETO": 30253.38,
            "DO_SFS": None,
            "DO_AFP": None,
        }
        expected.update(dict.fromkeys(EMPLOYER))
        slip.compute_sheet()
        self.assertAmounts(slip, expected)
        self._record_answer("D6", "marginal", D(2027, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, expected)
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        self.assertAlmostEqual(slip.l10n_do_other_pay_total, 30405.41, 2)
        self.assertEqual(run.state, "confirmed")

    def test_33_dp4(self):
        """Test 33 (DP4, R67): with DO_INC on the same payslip, the INFOTEP
        0.5 % applies to the bonus only or to both, as DP4 says."""
        self.answers(DP1="salario_vigente")
        run = self.confirmed_run()
        slip = self.payslip(self.ana, 2027, 4, {"DO_INC": 10000.0}, compute=False)
        self.pay(run)
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_INFOTEP_BONIF": 566.51})
        self._record_answer("DP4", "participacion_e_incentivos", D(2027, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_INFOTEP_BONIF": 616.51})
        used = slip.l10n_do_decision_ids.filtered(lambda d: d.code == "DP4")
        self.assertEqual(used.option_code, "participacion_e_incentivos")
        # Once answered, it applies to incentives paid without a bonus.
        other = self.payslip(self.gabriela, 2027, 5, {"DO_INC": 10000.0})
        self.assertAmounts(other, {"DO_INFOTEP_BONIF": 50.0})

    def test_33_dp4_unanswered(self):
        """DP4 (R12): a payslip that pays the bonus and DO_INC stops until
        DP4 is answered. A payslip with DO_INC and no bonus computes as before
        this module while DP4 has no answer (question Q-PS1 of the PR)."""
        self.answers(DP1="salario_vigente", DP4=None)
        run = self.confirmed_run()
        slip = self.payslip(self.ana, 2027, 4, {"DO_INC": 10000.0}, compute=False)
        self.pay(run)
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").compute_sheet()
        self.assertIn("DP4", str(error.exception))
        other = self.payslip(self.gabriela, 2027, 4, {"DO_INC": 10000.0})
        self.assertAmounts(other, {"DO_INC": 10000.0, "DO_INFOTEP_BONIF": None})
        self.assertNotIn("DP4", other.l10n_do_decision_ids.mapped("code"))

    def test_r66_refusals(self):
        """R66: payments are made from a confirmed run, by a payroll manager;
        a month whose payslip is already confirmed cannot take the bonus."""
        self.answers(DP1="salario_vigente")
        run = self.new_run()
        with self.assertRaises(UserError):
            run.with_user(self.manager).action_create_payments()
        run.with_user(self.manager).action_confirm()
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            run.with_user(self.officer).action_create_payments()
        self.confirm(self.gabriela, 2027, 4)
        with self.assertRaises(UserError) as error:
            run.with_user(self.manager).with_context(
                lang="es_DO"
            ).action_create_payments()
        self.assertEqual(
            str(error.exception),
            "Estas personas ya tienen confirmada la nómina del mes del pago y no "
            "pueden recibir en ella la participación: Gabriela Prueba Soto.",
        )
        self.assertFalse(run.payslip_ids)

    def test_r67_r68_items_and_structure(self):
        """R67, R68: the pay item and the deduction, their flags and Spanish
        names; every Dominican payslip can compute them while the structures
        keep their rules; the bonus structure of the company."""
        Rule = self.env["hr.salary.rule"].with_context(lang="es_DO")
        bonus = Rule.search([("code", "=", "DO_BONIF"), ("company_id", "=", False)])
        self.assertEqual(
            (
                bonus.name,
                bonus.l10n_do_tss_base,
                bonus.l10n_do_infotep_base,
                bonus.l10n_do_isr,
                bonus.l10n_do_irregular,
                bonus.l10n_do_ordinary,
                bonus.l10n_do_tss_field,
                bonus.category_id.code,
            ),
            (
                "Participación en los beneficios",
                "no",
                "no",
                "taxable",
                "yes",
                "no",
                "other",
                "DO_DEV",
            ),
        )
        withholding = Rule.search(
            [("code", "=", "DO_INFOTEP_BONIF"), ("company_id", "=", False)]
        )
        self.assertEqual(
            (withholding.name, withholding.category_id.code),
            ("Retención INFOTEP 0.5 %", "DO_DED"),
        )
        monthly = self.company.l10n_do_payroll_structure("monthly")
        self.assertNotIn(bonus, monthly.rule_ids)
        slip = self.payslip(self.ana, 2026, 3, compute=False)
        self.assertLess(bonus | withholding, slip._get_salary_rules())
        structure = self.company.l10n_do_payroll_structure("bonus")
        self.assertEqual(
            structure.with_context(lang="es_DO").name, "Pago de participación RD"
        )
        self.assertEqual(
            structure.rule_ids.sorted("sequence").mapped("code"),
            [
                "DO_BONIF",
                "DO_BRUTO",
                "DO_BASE_ISR",
                "DO_ISR_BRUTO",
                "DO_CRED_IR13",
                "DO_CRED_IR18",
                "DO_ISR",
                "DO_INFOTEP_BONIF",
                "DO_TOTAL_DESC",
                "DO_NETO",
            ],
        )
        self.assertEqual(structure, self.company.l10n_do_payroll_structure("bonus"))
