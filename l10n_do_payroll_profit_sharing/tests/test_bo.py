# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The INFOTEP bonus file BO (R70-R72 of specs/l10n_do_payroll_filings.md),
acceptance tests 32, 33 and 34."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import B5_SHA256, TSS_ANSWERS, ProfitSharingCase, example, sha256


@tagged("post_install", "-at_install")
class TestBo(ProfitSharingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._gabriela()
        cls.company.l10n_do_payroll_journal_id = cls.journal
        cls.Filing = cls.env["l10n_do.payroll.filing"]

    def paid_run(self, **values):
        run = self.new_run(**values)
        run.with_user(self.manager).action_confirm()
        run.with_user(self.manager).action_create_payments()
        return run

    def confirm_payslips(self, run):
        for slip in run.payslip_ids.sorted("id"):
            slip.compute_sheet()
            slip.action_payslip_done()

    def filing(self, kind="BO", month=4, year=2027, compute=True):
        filing = self.Filing.create(
            {
                "kind": kind,
                "company_id": self.company.id,
                "period_month": str(month),
                "period_year": year,
            }
        )
        if compute:
            self.spanish(filing).action_compute()
        return filing

    @staticmethod
    def content(filing):
        return filing.output_ids._l10n_do_bytes()

    def test_32_bo_file(self):
        """Test 32 (R70-R72): the BO of April 2027 after test 30's payslips
        are confirmed is Appendix B.5, byte for byte."""
        self.answers(DP1="salario_vigente")
        run = self.paid_run()
        self.confirm_payslips(run)
        self.assertEqual(run.state, "paid")
        filing = self.filing()
        self.assertEqual(
            [(line.employee_id, line.bonus_amount) for line in filing.line_ids],
            [(self.ana, 113302.56), (self.gabriela, 75535.04)],
        )
        filing.action_generate()
        self.assertEqual(filing.state, "generated")
        self.assertEqual(filing.file_name, "199000013_042027_BO.txt")
        content = self.content(filing)
        self.assertEqual(content, example("B5_BO_042027.txt"))
        self.assertEqual(sha256(content), B5_SHA256)
        self.assertEqual(filing.file_sha256, B5_SHA256)

    def bo_with_incentive(self, dp4):
        """Test 30's payments, Ana's April payslip also paying DO_INC
        10,000.00, every payslip confirmed; the BO of April 2027."""
        self.answers(DP1="salario_vigente", DP4=dp4)
        run = self.new_run()
        run.with_user(self.manager).action_confirm()
        slip = self.payslip(self.ana, 2027, 4, {"DO_INC": 10000.0}, compute=False)
        run.with_user(self.manager).action_create_payments()
        self.confirm_payslips(run)
        return slip, self.filing()

    def test_33_bo_only_profit_sharing(self):
        """Test 33 (DP4 solo_participacion, R67, R70): the BO amount is the
        bonus alone."""
        slip, filing = self.bo_with_incentive("solo_participacion")
        self.assertAmounts(slip, {"DO_INFOTEP_BONIF": 566.51})
        self.assertAlmostEqual(self.line_of(filing, self.ana), 113302.56, 2)

    def test_33_bo_with_incentives(self):
        """Test 33 (DP4 participacion_e_incentivos, R67, R70): the BO amount
        is the bonus and the incentive."""
        slip, filing = self.bo_with_incentive("participacion_e_incentivos")
        self.assertAmounts(slip, {"DO_INFOTEP_BONIF": 616.51})
        self.assertAlmostEqual(self.line_of(filing, self.ana), 123302.56, 2)
        self.assertAlmostEqual(self.line_of(filing, self.gabriela), 75535.04, 2)

    def line_of(self, filing, employee):
        return filing.line_ids.filtered(
            lambda line: line.employee_id == employee
        ).bonus_amount

    def test_34_am_with_a_leaver(self):
        """Test 34 (DT5): the AM of April 2027 with every April payslip
        confirmed. With DT5 incluir, Hugo's line carries his profit sharing
        as other remuneration and zero salaries; with excluir he has no line
        and T-W7 names him."""
        self._hugo()
        self._irene()
        self._jorge()
        self.answers(DP1="salario_vigente")
        for code, option in TSS_ANSWERS.items():
            self._record_answer(code, option, D(2025, 1, 1))
        self.confirm_months(self.hugo, 2026, range(1, 7))
        self.confirm_months(self.irene, 2026, range(7, 13))
        run = self.paid_run(profit=1500000.0)
        self.confirm_payslips(run)
        am = self.filing("AM")
        am.action_generate()
        records = self.content(am).decode("cp1252").split("\r\n")
        hugo = [r for r in records if r[5:16] == "99900000094"]
        self.assertEqual(len(hugo), 1)
        self.assertEqual(
            (hugo[0][169:185], hugo[0][201:217], hugo[0][217:233]),
            ("0000000000000.00", "0000000000000.00", "0000000030405.41"),
        )

        self._record_answer("DT5", "excluir", D(2027, 4, 1))
        other = self.filing("AM")
        other.action_generate()
        records = self.content(other).decode("cp1252").split("\r\n")
        self.assertFalse([r for r in records if r[5:16] == "99900000094"])
        warning = other.check_ids.filtered(lambda c: c.code == "T-W7")
        self.assertIn("Hugo Salida Mota", warning.message)

    def test_r70_r71_checks(self):
        """R70, R71: the BO stops while a payslip of the month is not
        confirmed (T-E2), is refused without lines (T-E3), and checks the
        identity of each line."""
        self.answers(DP1="salario_vigente")
        self.paid_run()
        with self.assertRaises(UserError) as error:
            self.filing()
        self.assertIn("Ana", str(error.exception))
        self.assertIn("sin confirmar", str(error.exception))
        empty = self.filing(month=3)
        self.assertEqual(empty.check_ids.mapped("code"), ["T-E3"])
        self.assertEqual(
            empty.check_ids.message, "El documento no tiene ninguna línea."
        )
        with self.assertRaises(UserError):
            empty.action_generate()
