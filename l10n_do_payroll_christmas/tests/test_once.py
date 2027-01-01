# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R27-R29 of specs/l10n_do_payroll_statutory_pay.md: the deadline (N-W1) and
one Christmas salary per employee and year (N-E1, test B12). Someone who
leaves is paid once, by the settlement or in December, never both: these
tests try to pay twice in every order. The settlement is step T2's; a test
structure that pays DO_NAV stands for it."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import PAY_DATE, DoChristmasCase

H3_RULES = (
    "rule_do_bruto",
    "rule_do_base_tss",
    "rule_do_base_infotep",
    "rule_do_sfs",
    "rule_do_afp",
    "rule_do_base_isr",
    "rule_do_isr_bruto",
    "rule_do_isr",
    "rule_do_total_desc",
    "rule_do_neto",
    "rule_do_sfs_pat",
    "rule_do_afp_pat",
    "rule_do_srl",
    "rule_do_infotep",
)


@tagged("post_install", "-at_install")
class TestChristmasOnce(DoChristmasCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A settlement that pays the Christmas salary, as step T2's will
        # (R27 with D13 ``con_liquidacion``, R80).
        christmas = cls.env["hr.salary.rule"].create(
            {
                "name": "Salario de Navidad en la liquidación (prueba)",
                "code": "DO_NAV",
                "sequence": 90,
                "category_id": cls.env.ref("l10n_do_payroll.category_earnings").id,
                "amount_select": "code",
                "condition_select": "python",
                "condition_python": "result = inputs.DO_NAV_LIQ and "
                "inputs.DO_NAV_LIQ.amount",
                "amount_python_compute": "result = inputs.DO_NAV_LIQ.amount",
                "l10n_do_tss_base": "no",
                "l10n_do_infotep_base": "no",
                "l10n_do_isr": "exempt",
                "l10n_do_irregular": "no",
                "l10n_do_ordinary": "no",
                "l10n_do_tss_field": "exempt",
                "l10n_do_exempt_code": "01",
                "l10n_do_partner": "none",
            }
        )
        christmas.with_company(cls.company).account_debit = cls._account("61010200")
        cls.env["hr.rule.input"].create(
            {"name": "Navidad (prueba)", "code": "DO_NAV_LIQ", "input_id": christmas.id}
        )
        cls.settlement_structure = cls.env["hr.payroll.structure"].create(
            {
                "name": "Liquidación de prueba",
                "code": "DO_LIQ_PRUEBA",
                "company_id": cls.company.id,
                "l10n_do_kind": "offcycle",
                "l10n_do_payslip_kind": "settlement",
                "rule_ids": [
                    Command.set(
                        christmas.ids
                        + [
                            cls.env.ref(f"l10n_do_payroll.{xmlid}").id
                            for xmlid in H3_RULES
                        ]
                    )
                ],
            }
        )

    def settlement(self, employee, end, christmas):
        """A settlement ending on ``end`` (T) that pays ``christmas`` as
        DO_NAV."""
        version = employee.l10n_do_version_on(end)
        slip = self.env["hr.payslip"].create(
            {
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_from": end.replace(day=1),
                "date_to": end,
                "contract_id": version.id,
                "struct_id": self.settlement_structure.id,
                "journal_id": self.journal.id,
                "l10n_do_pay_date": end,
            }
        )
        slip.input_line_ids.create(
            {
                "payslip_id": slip.id,
                "code": "DO_NAV_LIQ",
                "name": "DO_NAV_LIQ",
                "contract_id": version.id,
                "amount": christmas,
            }
        )
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NAV": christmas})
        return slip

    def assertRefused(self, payslips, number):
        with self.assertRaises(UserError) as error:
            payslips.action_payslip_done()
        self.assertIn(number, str(error.exception))
        return str(error.exception)

    def _luis(self):
        """Luis of B6, leaving on 2026-09-30: 9,375.00."""
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 9), 45000.0)
        self.leaves_on(self.luis, D(2026, 9, 30))

    # R28 -------------------------------------------------------------------------

    def test_b12_deadline(self):
        """B12 (R28): a Christmas payslip dated 2026-12-21 warns N-W1 and can
        still be confirmed; one dated 2026-12-20 does not warn."""
        self.year_history(self.ana, 60000.0)
        in_time = self.christmas(self.ana, pay_date=D(2026, 12, 20))
        self.assertFalse(self.messages(in_time, "N-W1"))
        slip = self.christmas(self.ana, pay_date=D(2026, 12, 21))
        [late] = self.messages(slip, "N-W1")
        self.assertIn("21/12/2026", late)
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")

    # R29 -------------------------------------------------------------------------

    def test_b12_second_refused(self):
        """B12 (R29): a second Christmas payslip for Ana for 2026 is refused
        with N-E1, naming the first."""
        self.year_history(self.ana, 60000.0)
        first = self.christmas(self.ana)
        first.action_payslip_done()
        second = self.christmas(self.ana, pay_date=D(2026, 12, 19))
        [message] = self.messages(second, "N-E1")
        self.assertIn(first.number, message)
        text = self.assertRefused(second, first.number)
        self.assertIn("N-E1", text)
        self.assertNotEqual(second.state, "done")

    def test_r29_two_confirmed_together(self):
        """R29: two drafts for the same employee and year, confirmed in one
        go (the run's confirmation skips the computation), are refused: the
        second is a second payment."""
        self.year_history(self.ana, 60000.0)
        first = self.christmas(self.ana)
        second = self.christmas(self.ana, pay_date=D(2026, 12, 19))
        self.assertFalse(self.messages(second, "N-E1"))
        with self.assertRaises(UserError):
            (first | second).with_context(
                without_compute_sheet=True
            ).action_payslip_done()
        self.assertEqual((first | second).mapped("state"), ["verify", "verify"])
        with self.assertRaises(UserError):
            (first | second).action_payslip_done()

    def test_r29_other_year_and_other_employee(self):
        """R29: the rule is per employee and year: Ana's 2025 Christmas salary
        and Eva's 2026 one are not second payments."""
        self.year_history(self.ana, 60000.0)
        self.history(self.ana, (2025, 1), (2025, 12), 60000.0)
        self.year_history(self.eva, 47660.0)
        self.christmas(self.ana).action_payslip_done()
        older = self.christmas(self.ana, pay_date=D(2025, 12, 18), year=2025)
        self.assertAmounts(older, {"DO_NAV": 60000.00})
        older.action_payslip_done()
        eva = self.christmas(self.eva)
        eva.action_payslip_done()
        self.assertEqual((older | eva).mapped("state"), ["done", "done"])

    def test_r29_after_reversal(self):
        """R29: a reversed Christmas payslip no longer counts: the corrected one
        is accepted."""
        self.year_history(self.ana, 60000.0)
        first = self.christmas(self.ana)
        first.action_payslip_done()
        (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip", active_id=first.id)
            .create({"reason": "Fecha de pago incorrecta"})
            .action_reverse()
        )
        self.assertTrue(first.l10n_do_reversed)
        second = self.christmas(self.ana, pay_date=D(2026, 12, 19))
        self.assertFalse(self.messages(second, "N-E1"))
        second.action_payslip_done()
        self.assertEqual(second.state, "done")

    # R27: a leaver, paid once ------------------------------------------------------

    def test_r27_settlement_then_december(self):
        """R27: Luis's settlement paid his Christmas salary; even with D13
        ``en_diciembre`` the December run leaves him out, and a Christmas
        payslip made by hand is refused (N-E1)."""
        self._luis()
        settlement = self.settlement(self.luis, D(2026, 9, 30), 9375.0)
        settlement.action_payslip_done()
        self.use("D13", "en_diciembre")
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Navidad 2026",
                "l10n_do_christmas": True,
                "l10n_do_christmas_year": 2026,
                "l10n_do_pay_date": PAY_DATE,
                "journal_id": self.journal.id,
            }
        )
        self.assertNotIn(self.luis, run._l10n_do_christmas_candidates())
        slip = self.christmas(self.luis)
        self.assertIn(settlement.number, self.messages(slip, "N-E1")[0])
        self.assertRefused(slip, settlement.number)

    def test_r27_december_then_settlement(self):
        """R27: Luis was paid in December (D13 ``en_diciembre``); a settlement
        that pays his Christmas salary again is refused (N-E1)."""
        self._luis()
        self.use("D13", "en_diciembre")
        run = self.christmas_run(self.luis)
        slip = self.slip_of(run, self.luis)
        self.assertAmounts(slip, {"DO_NAV": 9375.00})
        run.action_l10n_do_confirm()
        self.assertEqual(slip.state, "done")
        settlement = self.settlement(self.luis, D(2026, 9, 30), 9375.0)
        self.assertIn(slip.number, self.messages(settlement, "N-E1")[0])
        self.assertRefused(settlement, slip.number)

    def test_r27_run_confirms_one_of_two(self):
        """R27, R29: a Christmas payslip and a settlement confirmed together
        for the same year: only one can be."""
        self._luis()
        slip = self.christmas(self.luis)
        self.assertAmounts(slip, {"DO_NAV": 9375.00})
        settlement = self.settlement(self.luis, D(2026, 9, 30), 9375.0)
        with self.assertRaises(UserError):
            (slip | settlement).with_context(
                without_compute_sheet=True
            ).action_payslip_done()
        slip.action_payslip_done()
        self.assertRefused(settlement, slip.number)

    def test_r27_leaver_left_out_with_the_settlement(self):
        """R27, D13 ``con_liquidacion``: a leaver not paid yet is not added
        to the December run (the settlement pays them)."""
        self._luis()
        run = self.christmas_run(self.env["hr.employee"])
        self.assertNotIn(self.luis, run._l10n_do_christmas_candidates())
