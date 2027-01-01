# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R10, R20 of specs/l10n_do_payroll_statutory_pay.md on a company that has
answered no decision (test A7): the decisions D11-D13 are shipped with their
options and none is answered; a Christmas payslip that needs none computes."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll.tests.test_monthly import DoMonthlyCase

from .common import MODULE, PAY_DATE

APPENDIX_A = {
    "D11": (
        "¿Qué salario mínimo limita el salario de Navidad a cinco salarios mínimos?",
        ["minimo_empresa", "smn", "minimo_micro"],
    ),
    "D12": (
        "¿La parte del salario de Navidad que supera la doceava parte del salario "
        "anual está exenta del ISR?",
        ["exento", "exento_hasta_doceava"],
    ),
    "D13": (
        "¿Cuándo se paga el salario de Navidad de quien sale de la empresa?",
        ["con_liquidacion", "en_diciembre"],
    ),
}


@tagged("post_install", "-at_install")
class TestFreshCompany(DoMonthlyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )
        cls.gerardo = cls._employee("Gerardo Gerente Mota", 400000.0, "99900000177")

    def history(self, employee, wage):
        self.env["l10n_do.payroll.salary.history"].create(
            [
                {
                    "employee_id": employee.id,
                    "month": D(2026, month, 1),
                    "amount": wage,
                    "note": "Registro anterior de prueba",
                }
                for month in range(1, 12)
            ]
        )

    def christmas(self, employee):
        slip = self.env["hr.payslip"]._l10n_do_christmas_new(
            employee, 2026, PAY_DATE, journal=self.journal
        )
        return slip

    def test_a07_no_decision_needed(self):
        """A7 (R10): with no decision answered, Ana's Christmas payslip of B1
        computes (it needs none); B3's, Gerardo's, stops naming D11."""
        self.history(self.ana, 60000.0)
        slip = self.christmas(self.ana)
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NAV": 60000.00, "DO_NETO": 60000.00})
        self.assertFalse(slip.l10n_do_decision_ids)
        self.history(self.gerardo, 400000.0)
        message = self.compute_error(self.christmas(self.gerardo))
        self.assertIn("D11", message)
        self.assertNotIn("D12", message)

    def test_r20_decisions(self):
        """R10, R20: D11, D12 and D13 are shipped with their options in the
        order of Appendix A, each with its basis, their questions in Spanish,
        and none answered."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        for code, (question, options) in APPENDIX_A.items():
            with self.subTest(code=code):
                decision = es["l10n_do.payroll.decision"].search([("code", "=", code)])
                self.assertEqual(decision.question, question)
                self.assertEqual(decision.option_ids.mapped("code"), options)
                self.assertTrue(all(decision.option_ids.mapped("basis")))
                self.assertTrue(all(decision.option_ids.mapped("name")))
                self.assertFalse(decision.with_company(self.company).answered)

    def test_r26_leaver_needs_d13(self):
        """R10, R26: with an employee who left in the year and D13 unanswered,
        the December run does not guess when leavers are paid: it stops naming
        D13."""
        versions = self.carla.version_ids.sorted("date_version")
        versions[-1].contract_date_end = D(2026, 9, 30)
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Navidad 2026",
                "l10n_do_christmas": True,
                "l10n_do_christmas_year": 2026,
                "l10n_do_pay_date": PAY_DATE,
                "journal_id": self.journal.id,
            }
        )
        with self.assertRaises(UserError) as error:
            run._l10n_do_christmas_candidates()
        self.assertIn("D13", str(error.exception))

    def test_r20_structures_of_a_company(self):
        """R20: a company gets its own "Salario de Navidad RD", which is not
        taken for l10n_do_payroll's off-cycle structure, whichever is made
        first."""
        christmas = self.company.l10n_do_payroll_christmas_structure()
        offcycle = self.company.l10n_do_payroll_structure("offcycle")
        self.assertNotEqual(christmas, offcycle)
        self.assertEqual(christmas.company_id, self.company)
        self.assertEqual(christmas.l10n_do_payslip_kind, "christmas")
        self.assertEqual(offcycle.l10n_do_payslip_kind, "complement")
        self.assertEqual(self.company.l10n_do_payroll_christmas_structure(), christmas)
        self.assertEqual(
            sorted(christmas.rule_ids.mapped("code"))[:3],
            ["DO_AFP", "DO_AFP_PAT", "DO_BASE_INFOTEP"],
        )
        self.assertIn("DO_NAV", christmas.rule_ids.mapped("code"))
        for absent in ("DO_SAL", "DO_ANT", "DO_DESC", "DO_DEP", "DO_REEMB"):
            self.assertNotIn(absent, christmas.rule_ids.mapped("code"))
