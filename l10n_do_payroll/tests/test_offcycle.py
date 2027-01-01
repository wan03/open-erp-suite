# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section A of specs/l10n_do_payroll_statutory_pay.md, step P2: off-cycle
payslips and the month's withholding (R8), salary paid in advance (R9), and
the settlement computed as the last payslip of its month, with acceptance test
A6. Money is compared to the cent."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import D
from .statutory import DoStatutoryCase

# H3 R98 values that add up over the payslips of a month.
ADDITIVE = (
    "l10n_do_base_tss",
    "l10n_do_base_infotep",
    "l10n_do_base_isr",
    "l10n_do_isr_before_credits",
    "l10n_do_isr_withheld",
    "l10n_do_other_pay_total",
    "l10n_do_sfs_base",
    "l10n_do_afp_base",
    "l10n_do_srl_base",
)
# H3 test 5, commission case: Ana, March 2026, DO_COM 10,000.00.
COMMISSION_MONTH = {
    "DO_BRUTO": 70000.00,
    "DO_SFS": 2128.00,
    "DO_AFP": 2009.00,
    "DO_ISR": 5368.45,
    "DO_NETO": 60494.55,
    "DO_SFS_PAT": 4963.00,
    "DO_AFP_PAT": 4970.00,
    "DO_SRL": 770.00,
    "DO_INFOTEP": 700.00,
}


class DoOffCycleCase(DoStatutoryCase):
    def offcycle(
        self,
        employee,
        pay_date,
        inputs=None,
        period=None,
        advance=None,
        kind=None,
        compute=True,
        structure=None,
    ):
        """An off-cycle payslip of ``employee`` paid on ``pay_date``, for
        ``period`` (the pay date alone by default), paying in advance the
        salary of ``advance`` (a pair of dates) when given."""
        date_from, date_to = period or (pay_date, pay_date)
        version = employee.l10n_do_version_on(date_to)
        structure = structure or self.company.l10n_do_payroll_structure("offcycle")
        values = {
            "employee_id": employee.id,
            "company_id": self.company.id,
            "date_from": date_from,
            "date_to": date_to,
            "contract_id": version.id,
            "struct_id": structure.id,
            "journal_id": self.journal.id,
            "l10n_do_pay_date": pay_date,
        }
        if advance:
            values["l10n_do_advance_date_from"] = advance[0]
            values["l10n_do_advance_date_to"] = advance[1]
        if kind:
            values["l10n_do_payslip_kind"] = kind
        slip = self.env["hr.payslip"].create(values)
        for code, amount in (inputs or {}).items():
            slip.input_line_ids.create(
                {
                    "payslip_id": slip.id,
                    "code": code,
                    "name": code,
                    "contract_id": version.id,
                    "amount": amount,
                }
            )
        if compute:
            slip.compute_sheet()
        return slip

    def total(self, slips):
        """Line totals by code, added over ``slips``."""
        result = {}
        for slip in slips:
            for code, amount in self.amounts(slip).items():
                result[code] = round(result.get(code, 0.0) + amount, 2)
        return result

    def assertSameMonth(self, slips, expected, values=None):
        """The lines of ``slips`` add up, code by code, to ``expected``; and
        their R98 values to ``values`` when given."""
        got = self.total(slips)
        for code in set(expected) | set(got):
            with self.subTest(code=code):
                self.assertAlmostEqual(
                    got.get(code, 0.0), expected.get(code, 0.0), places=2
                )
        for field, amount in (values or {}).items():
            with self.subTest(field=field):
                self.assertAlmostEqual(
                    sum(slips.mapped(field)), amount, places=2
                )


@tagged("post_install", "-at_install")
class TestOffCycle(DoOffCycleCase):
    """R8: off-cycle payslips and the month so far."""

    def _commission_month(self):
        """H3 test 5's single March payslip with DO_COM 10,000.00: its lines and
        R98 values, then removed."""
        reference = self.payslip(self.ana, 2026, 3, inputs={"DO_COM": 10000.0})
        self.assertAmounts(reference, COMMISSION_MONTH)
        lines = self.amounts(reference)
        values = {field: reference[field] for field in ADDITIVE}
        reference.action_payslip_cancel()
        reference.unlink()
        return lines, values

    def test_a6_offcycle_then_regular(self):
        """A6 (R8): an off-cycle payslip dated 2026-03-10 with DO_COM 10,000.00
        only withholds SFS 304.00, AFP 287.00, ISR 0.00; the regular March
        payslip then withholds SFS 1,824.00, AFP 1,722.00, ISR 5,368.45; the
        two equal H3's test 5 line by line. R1: both count as ordinary
        salary."""
        lines, values = self._commission_month()
        off = self.offcycle(self.ana, D(2026, 3, 10), {"DO_COM": 10000.0})
        self.assertEqual(off.l10n_do_payslip_kind, "complement")
        self.assertEqual(off.l10n_do_month, D(2026, 3, 1))
        self.assertAmounts(
            off,
            {
                "DO_SAL": None,
                "DO_COM": 10000.00,
                "DO_SFS": 304.00,
                "DO_AFP": 287.00,
                "DO_ISR": 0.00,
                "DO_NETO": 9409.00,
            },
        )
        off.action_payslip_done()
        regular = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(
            regular,
            {
                "DO_SAL": 60000.00,
                "DO_SAL_ADEL": None,
                "DO_SFS": 1824.00,
                "DO_AFP": 1722.00,
                "DO_ISR": 5368.45,
            },
        )
        self.assertSameMonth(off | regular, lines, values)
        regular.action_payslip_done()
        self.assertEqual(
            self.env["hr.payslip"].l10n_do_ordinary_salary(
                self.ana, D(2026, 3, 1), D(2026, 3, 31)
            ),
            70000.0,
        )

    def test_r8_regular_then_offcycle(self):
        """R8: an off-cycle payslip after the confirmed regular one withholds
        the month so far less what the regular one withheld."""
        lines, values = self._commission_month()
        regular = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(regular, {"DO_ISR": 3486.65})
        regular.action_payslip_done()
        off = self.offcycle(self.ana, D(2026, 3, 20), {"DO_COM": 10000.0})
        self.assertAmounts(
            off, {"DO_SFS": 304.00, "DO_AFP": 287.00, "DO_ISR": 1881.80}
        )
        self.assertSameMonth(off | regular, lines, values)

    def test_r8_month_of_the_pay_date(self):
        """R8: an off-cycle payslip belongs to the month of its pay date, not
        to that of its period."""
        off = self.offcycle(
            self.ana,
            D(2026, 4, 2),
            {"DO_COM": 10000.0},
            period=(D(2026, 3, 31), D(2026, 3, 31)),
        )
        self.assertEqual(off.l10n_do_month, D(2026, 4, 1))
        off.action_payslip_done()
        self.assertAmounts(self.payslip(self.ana, 2026, 3), {"DO_ISR": 3486.65})
        self.assertAmounts(self.payslip(self.ana, 2026, 4), {"DO_ISR": 5368.45})

    def test_r8_fortnights_and_offcycle(self):
        """R8: D10 still governs the first fortnight's own payslip; the second
        withholds the month so far, the off-cycle payslip included; the three
        add up to the month."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        off = self.offcycle(self.enrique, D(2026, 3, 5), {"DO_COM": 10000.0})
        self.assertAmounts(off, {"DO_SFS": 304.00, "DO_AFP": 287.00, "DO_ISR": 0.00})
        self.assertNotIn("D10", off.l10n_do_decision_ids.mapped("code"))
        off.action_payslip_done()
        first = self.fortnight(self.enrique, D(2026, 3, 1), D(2026, 3, 15))
        self.assertAmounts(
            first,
            {
                "DO_SAL": 30000.00,
                "DO_SFS": 912.00,
                "DO_AFP": 861.00,
                "DO_ISR": 1743.33,
            },
        )
        first.action_payslip_done()
        second = self.fortnight(self.enrique, D(2026, 3, 16), D(2026, 3, 31))
        self.assertAmounts(
            second,
            {
                "DO_SAL": 30000.00,
                "DO_SFS": 912.00,
                "DO_AFP": 861.00,
                "DO_ISR": 3625.12,
            },
        )
        total = self.total(off | first | second)
        for code, amount in COMMISSION_MONTH.items():
            with self.subTest(code=code):
                self.assertAlmostEqual(total[code], amount, places=2)

    def test_r8_settlement_is_the_last_payslip(self):
        """R8, R1, A5: a settlement belongs to the month of T and is computed
        as the last payslip of its month, never as a first fortnight: Enrique,
        T 2026-03-10, paid on 5 April; its salary of 1 to 10 March is
        20,454.55 and its average daily wage 2,521.680344."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        self.history(self.enrique, (2025, 3), (2026, 2), 60000.0)
        self.leaves_on(self.enrique, D(2026, 3, 10))
        settlement = self.offcycle(
            self.enrique,
            D(2026, 4, 5),
            period=(D(2026, 3, 1), D(2026, 3, 10)),
            advance=(D(2026, 3, 1), D(2026, 3, 10)),
            kind="settlement",
        )
        self.assertEqual(settlement.l10n_do_month, D(2026, 3, 1))
        self.assertAmounts(
            settlement,
            {
                "DO_SAL": 20454.55,
                "DO_SFS": 621.82,
                "DO_AFP": 587.05,
                "DO_ISR": 0.00,
            },
        )
        self.assertNotIn("D10", settlement.l10n_do_decision_ids.mapped("code"))
        result = self.enrique.l10n_do_average_daily_wage(
            D(2026, 3, 10), payslip=settlement
        )
        self.assertMoney(result.ordinary_salary, 721099.71)
        self.assertEqual(self.rate(result.value), "2,521.680344")

    def test_r8_reversed_offcycle_not_counted(self):
        """R8: a reversed off-cycle payslip and its refund are not part of the
        month so far."""
        off = self.offcycle(self.ana, D(2026, 3, 10), {"DO_COM": 10000.0})
        off.action_payslip_done()
        off.with_context(l10n_do_reversal_reason="Prueba").sudo().refund_sheet()
        self.assertTrue(off.l10n_do_reversed)
        regular = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(
            regular, {"DO_SFS": 1824.00, "DO_AFP": 1722.00, "DO_ISR": 3486.65}
        )

    def test_r8_pay_date_and_advance_checked(self):
        """R8: an off-cycle payslip needs its pay date; the salary it pays in
        advance lies in one regular period."""
        off = self.offcycle(
            self.ana, D(2026, 3, 10), {"DO_COM": 10000.0}, compute=False
        )
        off.l10n_do_pay_date = False
        with self.assertRaises(UserError) as error:
            off.with_context(lang="es_DO").compute_sheet()
        self.assertIn("fecha de pago", str(error.exception))
        off.write(
            {
                "l10n_do_pay_date": D(2026, 3, 10),
                "l10n_do_advance_date_from": D(2026, 3, 20),
                "l10n_do_advance_date_to": D(2026, 4, 5),
            }
        )
        with self.assertRaises(UserError) as error:
            off.with_context(lang="es_DO").compute_sheet()
        self.assertIn("un mismo período", str(error.exception))

    def test_r8_offcycle_payslips_are_not_duplicates(self):
        """R8, H3 R73: several off-cycle payslips of a month, and the regular
        one, are not duplicates of each other."""
        first = self.offcycle(self.ana, D(2026, 3, 10), {"DO_COM": 1000.0})
        first.action_payslip_done()
        second = self.offcycle(self.ana, D(2026, 3, 10), {"DO_COM": 2000.0})
        self.assertNotIn("D-C8", second.l10n_do_check_ids.mapped("code"))
        second.action_payslip_done()
        regular = self.payslip(self.ana, 2026, 3)
        self.assertNotIn("D-C8", regular.l10n_do_check_ids.mapped("code"))
        self.assertAmounts(regular, {"DO_SFS": 1824.00})

    def test_r8_kind_from_the_structure(self):
        """R8: an off-cycle structure names the kind of its payslips (the
        extension point of the Christmas, vacation and termination
        structures); a settlement belongs to the month of its end."""
        christmas = self.company.l10n_do_payroll_structure("offcycle").copy(
            {"name": "Estructura de prueba", "l10n_do_payslip_kind": "christmas"}
        )
        slip = self.offcycle(
            self.ana, D(2026, 12, 18), compute=False, structure=christmas
        )
        self.assertEqual(slip.l10n_do_payslip_kind, "christmas")
        self.assertEqual(slip.l10n_do_month, D(2026, 12, 1))
        regular = self.payslip(self.ana, 2026, 3, compute=False)
        self.assertEqual(regular.l10n_do_payslip_kind, "regular")
        self.assertEqual(regular.l10n_do_month, D(2026, 3, 1))
        slip.write(
            {
                "l10n_do_payslip_kind": "settlement",
                "date_from": D(2026, 11, 1),
                "date_to": D(2026, 11, 30),
            }
        )
        self.assertEqual(slip.l10n_do_month, D(2026, 11, 1))

    def test_r8_spanish(self):
        """R8, R9, R91: the structure, the fields and the new line read in
        Spanish."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        self.assertEqual(
            es.ref("l10n_do_payroll.structure_offcycle").name,
            "Nómina complementaria RD",
        )
        self.assertEqual(
            es.ref("l10n_do_payroll.rule_do_sal_adel").name,
            "Salario pagado por adelantado",
        )
        fields = es["hr.payslip"]._fields

        def label(name):
            return fields[name]._description_string(es)

        self.assertEqual(label("l10n_do_pay_date"), "Fecha de pago")
        self.assertEqual(label("l10n_do_month"), "Mes de retención")
        self.assertEqual(label("l10n_do_payslip_kind"), "Tipo de nómina")
        self.assertEqual(
            label("l10n_do_advance_date_from"), "Salario adelantado desde"
        )
        self.assertEqual(label("l10n_do_advance_date_to"), "Salario adelantado hasta")
        kinds = dict(fields["l10n_do_payslip_kind"]._description_selection(es))
        self.assertEqual(
            kinds,
            {
                "regular": "Regular",
                "vacation": "Pago de vacaciones",
                "christmas": "Salario de Navidad",
                "settlement": "Liquidación",
                "complement": "Complemento",
            },
        )


@tagged("post_install", "-at_install")
class TestSalaryInAdvance(DoOffCycleCase):
    """R9: salary of a regular period paid by an off-cycle payslip."""

    def setUp(self):
        super().setUp()
        # What the vacation module will do with a "Vacaciones" leave (R57):
        # the days from 20 July are taken out of July's paid time.
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 7, 20), D(2026, 7, 31))

    def vacation_pay(self, **extra):
        return self.offcycle(
            self.tomas,
            D(2026, 7, 17),
            {"DO_VAC": 35249.69},
            period=(D(2026, 7, 1), D(2026, 7, 19)),
            advance=(D(2026, 7, 1), D(2026, 7, 19)),
            kind="vacation",
            **extra,
        )

    def test_r9_salary_in_advance(self):
        """R9 with the amounts of D4: the off-cycle payslip dated 2026-07-17
        pays the salary of 1 to 19 July, 34,800.00 (116 of 200 hours), with
        the vacation pay typed: SFS 2,129.51, AFP 2,010.43, ISR 5,377.80, net
        60,531.95. July's regular payslip pays its salary 34,800.00 and
        DO_SAL_ADEL -34,800.00, withholds nothing, net 0.00."""
        off = self.vacation_pay()
        self.assertAmounts(
            off,
            {
                "DO_SAL": 34800.00,
                "DO_VAC": 35249.69,
                "DO_SFS": 2129.51,
                "DO_AFP": 2010.43,
                "DO_ISR": 5377.80,
                "DO_NETO": 60531.95,
            },
        )
        off.action_payslip_done()
        july = self.payslip(self.tomas, 2026, 7)
        self.assertAmounts(
            july,
            {
                "DO_SAL": 34800.00,
                "DO_SAL_ADEL": -34800.00,
                "DO_SFS": 0.00,
                "DO_AFP": 0.00,
                "DO_ISR": 0.00,
                "DO_NETO": 0.00,
            },
        )
        july.action_payslip_done()
        self.assertEqual(july.state, "done")
        self.assertAlmostEqual(
            self.env["hr.payslip"].l10n_do_ordinary_salary(
                self.tomas, D(2026, 7, 1), D(2026, 7, 31)
            ),
            70049.69,
            places=2,
        )
        # The salary is paid once: a second off-cycle payslip for the same days
        # pays none of it.
        again = self.vacation_pay()
        self.assertAmounts(again, {"DO_SAL": None, "DO_VAC": 35249.69})

    def test_r9_d7_no(self):
        """R9 and D4 with D7 ``no``: SFS 1,057.92, AFP 998.76, ISR 5,794.45, net
        62,198.56."""
        self.answer("D7", "no", D(2025, 1, 1))
        self.assertAmounts(
            self.vacation_pay(),
            {
                "DO_SFS": 1057.92,
                "DO_AFP": 998.76,
                "DO_ISR": 5794.45,
                "DO_NETO": 62198.56,
            },
        )

    def test_r9_same_flags_as_salary(self):
        """R9: DO_SAL_ADEL carries the flags of DO_SAL and its account
        (Appendix B: 61010100); every regular Dominican payslip computes it,
        while the structures keep H3's list of rules (H3 R54)."""
        salary = self.env.ref("l10n_do_payroll.rule_do_sal")
        advance = self.env.ref("l10n_do_payroll.rule_do_sal_adel")
        for name in (
            "l10n_do_tss_base",
            "l10n_do_infotep_base",
            "l10n_do_isr",
            "l10n_do_irregular",
            "l10n_do_ordinary",
            "l10n_do_tss_field",
        ):
            self.assertEqual(advance[name], salary[name], name)
        monthly = self.payslip(self.ana, 2026, 3, compute=False)
        fortnight = self.fortnight(
            self.enrique, D(2026, 3, 1), D(2026, 3, 15), compute=False
        )
        offcycle = self.offcycle(self.ana, D(2026, 3, 10), compute=False)
        for slip, included in ((monthly, True), (fortnight, True), (offcycle, False)):
            with self.subTest(structure=slip.struct_id.name):
                self.assertEqual(advance in slip._get_salary_rules(), included)
                self.assertNotIn(advance, slip.struct_id.rule_ids)
        self.company._l10n_do_payroll_map_accounts()
        self.assertEqual(
            advance.with_company(self.company).account_debit.code, "61010100"
        )
