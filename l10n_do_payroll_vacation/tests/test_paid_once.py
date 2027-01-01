# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #344: days already paid before a vacation are never paid again by a
regular payslip, and vacation days are paid once: a vacation that crosses two
fortnights, one shortened or cancelled after it was paid, and one that starts
while a payslip is a draft. Also the payout of R62."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll.tests.statutory import collector

from .common import DoVacationCase

SALARY = ("DO_SAL", "DO_SAL_ADEL")


@tagged("post_install", "-at_install")
class TestPaidOnce(DoVacationCase):
    def setUp(self):
        super().setUp()
        self.use("D18", "medio_dia")

    def salary(self, slips):
        return round(
            sum(line.total for line in slips.line_ids if line.code in SALARY), 2
        )

    def vac(self, slips):
        return round(
            sum(line.total for line in slips.line_ids if line.code == "DO_VAC"), 2
        )

    def test_two_fortnights(self):
        """Enrique, paid twice a month, takes 14 days from Monday 2026-07-13 to
        Wednesday 2026-07-29, paid on 2026-07-10 with the salary of 1 to 12
        July. Each fortnight takes its own vacation days out of the pay: over
        July the salary paid is that of the 88 of 200 hours worked, and the
        vacation is paid once."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        leave = self.vacation(self.enrique, D(2026, 7, 13), D(2026, 7, 29))
        self.assertEqual(leave.number_of_days, 14.0)
        off = self.pay(leave, D(2026, 7, 10))
        self.assertEqual(
            (off.l10n_do_advance_date_from, off.l10n_do_advance_date_to),
            (D(2026, 7, 1), D(2026, 7, 12)),
        )
        self.assertAmounts(off, {"DO_SAL": 22500.00, "DO_VAC": 35249.69})
        off.action_payslip_done()
        first = self.fortnight(self.enrique, D(2026, 7, 1), D(2026, 7, 15))
        self.assertAmounts(first, {"DO_SAL": 22500.00, "DO_SAL_ADEL": -22500.00})
        first.action_payslip_done()
        second = self.fortnight(self.enrique, D(2026, 7, 16), D(2026, 7, 31))
        second.action_payslip_done()
        slips = off | first | second
        self.assertEqual(self.salary(slips), 26400.00)
        self.assertEqual(self.vac(slips), 35249.69)

    def test_shortened_after_paid(self):
        """Tomás's 14 days from 2026-07-20, paid and confirmed, are shortened
        to end on 2026-07-31 (10.5 days) before July and August are paid:
        July still pays 1 to 19 July in advance only, August pays its whole
        salary, and the 3.5 days paid and not taken are not paid again with
        his next vacation."""
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.pay(leave, D(2026, 7, 17)).action_payslip_done()
        self.reschedule(leave, D(2026, 7, 31))
        self.assertEqual(leave.number_of_days, 10.5)
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(july, {"DO_SAL": 34800.00, "DO_SAL_ADEL": -34800.00})
        august = self.payslip(self.tomas, 2026, 8)
        self.assertAmounts(august, {"DO_SAL": 60000.00, "DO_VAC": None})
        self.assertEqual(self.tomas._l10n_do_vacation_credit(), 3.5)
        later = self.vacation(self.tomas, D(2026, 10, 5), D(2026, 10, 9))
        slip = self.pay(later, D(2026, 10, 2))
        self.assertEqual(
            (later.l10n_do_vacation_days_credit, later.l10n_do_vacation_days_paid),
            (3.5, 1.5),
        )
        self.assertAmounts(slip, {"DO_VAC": 3776.75})
        self.assertTrue(self.warnings(slip, "V-I1"))

    def test_cancelled_after_paid(self):
        """Tomás's paid vacation is refused before it starts: July's regular
        payslip pays the days worked from 20 July (60,000.00 less the 34,800.00
        paid in advance), and the 14 days paid stay paid: his next vacation of
        14 days pays no vacation again (information V-I1)."""
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.pay(leave, D(2026, 7, 17)).action_payslip_done()
        leave.action_refuse()
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(july, {"DO_SAL": 60000.00, "DO_SAL_ADEL": -34800.00})
        self.assertEqual(self.tomas._l10n_do_vacation_credit(), 14)
        later = self.vacation(self.tomas, D(2026, 10, 5), D(2026, 10, 21))
        self.assertEqual(later.number_of_days, 14.0)
        slip = self.pay(later, D(2026, 10, 2))
        self.assertAmounts(slip, {"DO_VAC": None})
        self.assertTrue(self.warnings(slip, "V-I1"))
        self.assertEqual(later.l10n_do_vacation_days_credit, 14.0)
        slip.action_payslip_done()
        self.assertEqual(self.tomas._l10n_do_vacation_credit(), 0)

    def test_change_in_a_confirmed_period_refused(self):
        """Days that a confirmed regular payslip already took out of the pay,
        or paid, cannot change: July is confirmed, so the vacation cannot end
        on 24 July nor be refused; August's days can change."""
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.pay(leave, D(2026, 7, 17)).action_payslip_done()
        self.payslip(self.tomas, 2026, 7).action_payslip_done()
        with self.assertRaises(UserError):
            self.reschedule(leave, D(2026, 7, 24))
        with self.assertRaises(UserError):
            leave.action_refuse()
        self.reschedule(leave, D(2026, 8, 3))
        self.assertAmounts(
            self.payslip(self.tomas, 2026, 8), {"DO_SAL": 60000.00 * 176 / 188}
        )
        late = self.vacation(self.ana, D(2026, 7, 6), D(2026, 7, 10), approve=False)
        self.payslip(self.ana, 2026, 7).action_payslip_done()
        with self.assertRaises(UserError):
            late.action_approve()

    def test_starts_while_a_payslip_is_a_draft(self):
        """July's regular payslip is computed (full salary) before the
        vacation from 20 July is approved and paid; confirmed afterwards, even
        where payslips are not computed on confirmation, it pays 1 to 19 July
        once and takes the vacation days out."""
        self.env["ir.config_parameter"].sudo().set_param(
            "payroll.prevent_compute_on_confirm", "True"
        )
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(july, {"DO_SAL": 60000.00, "DO_SAL_ADEL": None})
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.pay(leave, D(2026, 7, 17)).action_payslip_done()
        july.action_payslip_done()
        self.assertEqual(july.state, "done")
        self.assertAmounts(
            july, {"DO_SAL": 34800.00, "DO_SAL_ADEL": -34800.00, "DO_NETO": 0.00}
        )

    def test_payslip_paying_a_refused_vacation(self):
        """A vacation refused while the payslip that pays it is a draft is no
        longer paid by it."""
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        off = self.pay(leave, D(2026, 7, 17))
        leave.action_refuse()
        off.compute_sheet()
        self.assertFalse(leave.l10n_do_vacation_payslip_id)
        self.assertAmounts(off, {"DO_VAC": None})


@tagged("post_install", "-at_install")
class TestPayout(DoVacationCase):
    """R62: the payout of unused vacation, computed here for the settlement of
    the termination module; the amounts are those of tests E1, E4 and E10."""

    def setUp(self):
        super().setUp()
        self.use("D18", "dia_completo")
        self.use("D20", "escala_180_siempre")

    def test_e1_ana(self):
        """E1 (R62, D20): Ana, T 2026-09-30, her 18 days of 2026 all taken
        (2 to 21 February, D18 dia_completo):
        9 proportional days ("more than 8 months") 22,660.51; none with
        escala_180_primer_anio."""
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 1, 4))
        self.vacation(self.ana, D(2026, 2, 2), D(2026, 2, 21))
        self.assertEqual(self.ana.l10n_do_vacation_balance(), 0)
        payout = self.ana.l10n_do_vacation_payout(D(2026, 9, 30))
        self.assertEqual(
            (payout.remaining, payout.proportional, payout.days), (0, 9, 9)
        )
        self.assertEqual(float(payout.amount), 22660.51)
        self.use("D20", "escala_180_primer_anio")
        self.assertEqual(
            float(self.ana.l10n_do_vacation_payout(D(2026, 9, 30)).amount), 0
        )

    def test_e4_rosa(self):
        """E4 (R62): Rosa's 14 days of 2026 untaken + 7 proportional = 21 days
        × 66,000.00 ÷ 23.83 = 58,161.98."""
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 3, 1))
        payout = self.rosa.l10n_do_vacation_payout(D(2026, 9, 30))
        self.assertEqual((payout.remaining, payout.proportional), (14, 7))
        self.assertEqual(float(payout.amount), 58161.98)

    def test_e10_pablo(self):
        """E10 (R62): Pablo, T 2026-04-15 (2 years, 11 months, 14 days): 12
        days ("more than 11 months") 17,624.84."""
        payout = self.pablo.l10n_do_vacation_payout(D(2026, 4, 15))
        self.assertEqual(float(payout.amount), 17624.84)

    def test_r62_needs_d20(self):
        """R62: D20 is needed only with proportional days: Luis, T 2026-09-30
        (2 months, 15 days), has none."""
        found = collector()
        payout = self.luis.l10n_do_vacation_payout(D(2026, 9, 30), found)
        self.assertEqual(float(payout.amount), 0.0)
        self.assertNotIn("D20", found.decisions)
        found = collector()
        self.pablo.l10n_do_vacation_payout(D(2026, 4, 15), found)
        self.assertIn("D20", found.decisions)

    def test_r62_days_paid_in_advance(self):
        """Issue #344, R62: days paid with a vacation later cancelled are not
        paid again by the payout."""
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 3, 1))
        leave = self.vacation(self.rosa, D(2026, 8, 3), D(2026, 8, 7))
        self.pay(leave, D(2026, 7, 31)).action_payslip_done()
        leave.action_refuse()
        payout = self.rosa.l10n_do_vacation_payout(D(2026, 9, 30))
        self.assertEqual((payout.credit, payout.days), (5, 16))

    def test_r62_vacation_after_the_end(self):
        """R62: the days of a vacation approved for after T and not paid are
        paid out (it will never be taken); once its pay is confirmed, they are
        not paid again."""
        self.Employee.l10n_do_create_vacation_allocations(D(2026, 3, 1))
        leave = self.vacation(self.rosa, D(2026, 10, 5), D(2026, 10, 9))
        payout = self.rosa.l10n_do_vacation_payout(D(2026, 9, 30))
        self.assertEqual((payout.remaining, payout.days), (14, 21))
        self.assertEqual(float(payout.amount), 58161.98)
        self.pay(leave, D(2026, 9, 25)).action_payslip_done()
        payout = self.rosa.l10n_do_vacation_payout(D(2026, 9, 30))
        self.assertEqual((payout.remaining, payout.days), (9, 16))

    def test_r83_account(self):
        """R83, Appendix B: the vacation payout debits 61010400, as the
        vacation pay does, once the company's accounts are mapped (as a
        confirmation maps them)."""
        self.company._l10n_do_payroll_map_accounts()
        nod = self.env.ref("l10n_do_payroll_vacation.rule_do_vac_nod")
        nod = nod.with_company(self.company)
        self.assertEqual(nod.account_debit.code, "61010400")
        self.assertFalse(nod.account_credit)

    def test_r62_flags(self):
        """R62, Appendix B: DO_VAC_NOD has the flags of DO_VAC except that it
        is not ordinary salary."""
        vac = self.env.ref("l10n_do_payroll.rule_do_vac")
        nod = self.env.ref("l10n_do_payroll_vacation.rule_do_vac_nod")
        for name in (
            "l10n_do_tss_base",
            "l10n_do_infotep_base",
            "l10n_do_isr",
            "l10n_do_irregular",
            "l10n_do_tss_field",
        ):
            self.assertEqual(nod[name], vac[name], name)
        self.assertEqual((vac.l10n_do_ordinary, nod.l10n_do_ordinary), ("yes", "no"))
