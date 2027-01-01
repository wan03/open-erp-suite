# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section B of specs/l10n_do_payroll_statutory_pay.md, the Christmas salary:
acceptance tests B1-B7, B9-B11 and B13, with R20, R23, R26 and R27. Every
amount is compared to the cent."""

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import MODULE, PAY_DATE, DoChristmasCase

STATEMENT = f"{MODULE}.report_constancia_navidad"


class DoChristmasDocumentMixin:
    def statement(self, employee, date_to=None):
        """The written statement of R27 as HTML, in Spanish."""
        data = {"date_to": str(date_to)} if date_to else None
        html = (
            self.env["ir.actions.report"]
            .with_context(lang="es_DO")
            ._render_qweb_html(STATEMENT, employee.ids, data=data)[0]
        )
        return html.decode() if isinstance(html, bytes) else html


@tagged("post_install", "-at_install")
class TestChristmasSalary(DoChristmasDocumentMixin, DoChristmasCase):
    """R20-R23, R26: the amount of the Christmas salary."""

    def test_b01_december_run(self):
        """B1 (R20, R21, R22, R26; survey Example E): a run "Navidad 2026" with
        Ana: 11 months of history and December projected at 60,000.00 (N-I2):
        720,000.00 ÷ 12 = DO_NAV 60,000.00; no SFS, AFP, ISR or INFOTEP line;
        net 60,000.00."""
        self.year_history(self.ana, 60000.0)
        run = self.christmas_run(self.ana)
        slip = self.slip_of(run, self.ana)
        self.assertEqual(slip.struct_id.name, "Salario de Navidad RD")
        self.assertEqual(slip.l10n_do_payslip_kind, "christmas")
        self.assertEqual(slip.l10n_do_christmas_year, 2026)
        self.assertEqual(slip.l10n_do_pay_date, PAY_DATE)
        self.assertEqual(slip.l10n_do_month, D(2026, 12, 1))
        self.assertAmounts(
            slip,
            {
                "DO_NAV": 60000.00,
                "DO_NAV_EXTRA": None,
                "DO_NAV_GRAV": None,
                "DO_BRUTO": 60000.00,
                "DO_SFS": None,
                "DO_AFP": None,
                "DO_ISR": None,
                "DO_INFOTEP": None,
                "DO_NETO": 60000.00,
            },
        )
        self.assertAlmostEqual(slip.l10n_do_christmas_ordinary, 720000.00, places=2)
        self.assertAlmostEqual(slip.l10n_do_christmas_twelfth, 60000.00, places=2)
        self.assertEqual(slip.l10n_do_christmas_projected, "12/2026: 60,000.00")
        [projected] = self.messages(slip, "N-I2")
        self.assertIn("12/2026", projected)
        self.assertIn("60,000.00", projected)
        self.assertFalse(self.messages(slip, "N-I1"), "the cap does not apply")
        self.assertEqual(slip.l10n_do_exempt_income, {"01": 60000.0})
        run.action_l10n_do_confirm()
        self.assertEqual(slip.state, "done")

    def test_b02_leaver_statement(self):
        """B2 (R21, R27; survey Example E): a leaver on 2026-07-31 with
        60,000.00 a month from January: 420,000.00 ÷ 12 = 35,000.00; the
        "Constancia de salario de Navidad" printed at termination shows
        35,000.00."""
        self.history(self.tomas, (2026, 1), (2026, 7), 60000.0)
        self.leaves_on(self.tomas, D(2026, 7, 31))
        salary = self.tomas.l10n_do_christmas_salary(2026)
        self.assertEqual(salary.date_to, D(2026, 7, 31))
        self.assertMoney(salary.ordinary_salary, 420000.00)
        self.assertMoney(salary.amount, 35000.00)
        self.assertFalse(salary.projected)
        html = self.statement(self.tomas)
        for text in (
            "Constancia de salario de Navidad",
            "Tomás Licencia Ortiz",
            "99900000110",
            "01/01/2026",
            "31/07/2026",
            "420,000.00",
            "35,000.00",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_b03_cap(self):
        """B3 (R23, D11; survey Example E): Gerardo, 400,000.00 all year: more
        than the smallest cap (84,966.00), so computing stops naming D11.
        ``minimo_empresa`` 137,448.00 (medium company), 149,940.00 with the
        size tier ``grande`` from 2026-01-01; ``smn`` 116,115.00;
        ``minimo_micro`` 84,966.00. N-I1 names the cap and the option. Ana
        (60,000.00) computes without D11."""
        self.year_history(self.gerardo, 400000.0)
        slip = self.christmas(self.gerardo, compute=False)
        self.assertIn("D11", self.compute_error(slip))
        self.use("D11", "minimo_empresa")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NAV": 137448.00, "DO_NETO": 137448.00})
        self.assertAlmostEqual(slip.l10n_do_christmas_twelfth, 400000.00, places=2)
        self.assertAlmostEqual(slip.l10n_do_christmas_cap, 137448.00, places=2)
        [capped] = self.messages(slip, "N-I1")
        self.assertIn("137,448.00", capped)
        self.assertIn(slip.l10n_do_christmas_cap_option, capped)
        self.assertIn("D11", slip.l10n_do_decision_ids.mapped("code"))
        self._company_figure("DO_COMPANY_SIZE", "grande", D(2026, 1, 1))
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NAV": 149940.00})
        for option, amount in (("smn", 116115.00), ("minimo_micro", 84966.00)):
            with self.subTest(option=option):
                self.use("D11", option)
                slip.compute_sheet()
                self.assertAmounts(slip, {"DO_NAV": amount, "DO_NETO": amount})
                [capped] = self.messages(slip, "N-I1")
                self.assertIn(f"{amount:,.2f}", capped)
        self.year_history(self.ana, 60000.0)
        ana = self.christmas(self.ana)
        self.assertAmounts(ana, {"DO_NAV": 60000.00})
        self.assertNotIn("D11", ana.l10n_do_decision_ids.mapped("code"))

    def test_b04_raise(self):
        """B4 (R21, R1, R22): 60,000.00 from January to June 2026 and 66,000.00
        from July: (6 × 60,000.00 + 6 × 66,000.00) ÷ 12 = 63,000.00, December
        projected at the new wage."""
        self.history(self.rosa, (2026, 1), (2026, 6), 60000.0)
        self.history(self.rosa, (2026, 7), (2026, 11), 66000.0)
        slip = self.christmas(self.rosa)
        self.assertAmounts(slip, {"DO_NAV": 63000.00})
        self.assertEqual(slip.l10n_do_christmas_projected, "12/2026: 66,000.00")

    def test_b05_unpaid_leave(self):
        """B5 (R21, R2): Tomás's March 2026 payslip paid 47,500.00 (unpaid
        leave 9-13 March, D1 ``horas``): (11 × 60,000.00 + 47,500.00) ÷ 12 =
        58,958.33."""
        self.year_history(self.tomas, 60000.0, skip={(2026, 3)})
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 3, 9), D(2026, 3, 13))
        march = self.payslip(self.tomas, 2026, 3)
        self.assertAmounts(march, {"DO_SAL": 47500.00})
        march.action_payslip_done()
        slip = self.christmas(self.tomas)
        self.assertAmounts(slip, {"DO_NAV": 58958.33})
        self.assertAlmostEqual(slip.l10n_do_christmas_ordinary, 707500.00, places=2)

    def test_b06_less_than_three_months(self):
        """B6 (R21): Luis, history July 2026 22,500.00 and August 45,000.00,
        leaves on 2026-09-30 with 45,000.00 for September on his last payslip:
        (22,500.00 + 45,000.00 + 45,000.00) ÷ 12 = 9,375.00. The settlement
        itself is step T2's; here September's payslip stands for it."""
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        self.leaves_on(self.luis, D(2026, 9, 30))
        september = self.payslip(self.luis, 2026, 9)
        self.assertAmounts(september, {"DO_SAL": 45000.00})
        salary = self.luis.l10n_do_christmas_salary(
            2026, date_to=D(2026, 9, 30), payslip=september
        )
        self.assertMoney(salary.amount, 9375.00)
        september.action_payslip_done()
        self.assertIn("9,375.00", self.statement(self.luis))

    def test_b07_overtime_excluded(self):
        """B7 (R1, R21): Eva with confirmed March 2026 overtime of 2,025.00:
        Christmas salary 47,660.00."""
        self.year_history(self.eva, 47660.0, skip={(2026, 3)})
        march = self.payslip(self.eva, 2026, 3, inputs={"DO_HEX": 2025.0})
        self.assertAmounts(march, {"DO_SAL": 47660.00, "DO_HEX": 2025.00})
        march.action_payslip_done()
        slip = self.christmas(self.eva)
        self.assertAmounts(slip, {"DO_NAV": 47660.00})

    def test_b10_uncapped_run(self):
        """B10 (R24): a run for Bruno (300,000.00) and Ana with D11
        ``minimo_empresa`` and "pay one twelfth without the cap": Bruno's
        DO_NAV 137,448.00 and DO_NAV_EXTRA 162,552.00; Ana's DO_NAV_EXTRA
        0.00. Both exempt under either D12 option (not above one twelfth)."""
        self.use("D11", "minimo_empresa")
        self.year_history(self.bruno, 300000.0)
        self.year_history(self.ana, 60000.0)
        run = self.christmas_run(self.bruno | self.ana, uncapped=True)
        bruno, ana = self.slip_of(run, self.bruno), self.slip_of(run, self.ana)
        self.assertTrue(bruno.l10n_do_christmas_uncapped)
        self.assertAmounts(
            bruno,
            {
                "DO_NAV": 137448.00,
                "DO_NAV_EXTRA": 162552.00,
                "DO_NAV_GRAV": None,
                "DO_ISR": None,
                "DO_NETO": 300000.00,
            },
        )
        self.assertAmounts(ana, {"DO_NAV": 60000.00, "DO_NAV_EXTRA": None})
        self.assertNotIn("D12", bruno.l10n_do_decision_ids.mapped("code"))
        for option in ("exento", "exento_hasta_doceava"):
            with self.subTest(option=option):
                self.use("D12", option)
                bruno.compute_sheet()
                self.assertAmounts(
                    bruno, {"DO_NAV_EXTRA": 162552.00, "DO_NAV_GRAV": None}
                )
                self.assertAlmostEqual(bruno.l10n_do_christmas_taxable, 0.0)
                self.assertEqual(bruno.l10n_do_exempt_income, {"01": 300000.0})
        # Without the option, the extra is never added (R24).
        run.l10n_do_christmas_uncapped = False
        self.assertFalse(bruno.l10n_do_christmas_uncapped)
        bruno.compute_sheet()
        self.assertAmounts(bruno, {"DO_NAV": 137448.00, "DO_NAV_EXTRA": None})

    def test_b13_accounting(self):
        """B13 (R31): Ana's B1 payslip posts debit 61010200 60,000.00 and
        credit 21010600 60,000.00, partner Ana."""
        self.year_history(self.ana, 60000.0)
        slip = self.christmas(self.ana)
        slip.action_payslip_done()
        lines = sorted(
            (
                line.account_id.code,
                line.debit,
                line.credit,
                line.partner_id == self.ana.work_contact_id,
            )
            for line in slip.move_id.line_ids
        )
        self.assertEqual(
            lines,
            [("21010600", 0.0, 60000.0, True), ("61010200", 60000.0, 0.0, False)],
        )


@tagged("post_install", "-at_install")
class TestChristmasTax(DoChristmasCase):
    """R24, R25, D12 and R8: above one twelfth of the year's ordinary
    salary (B9)."""

    def _december(self):
        return self.payslip(self.ana, 2026, 12)

    def test_b09_stops_naming_d12(self):
        """B9 (R24, R25): Ana's Christmas payslip with DO_NAV_EXTRA 30,000.00
        typed (total 90,000.00, the limit 720,000.00 ÷ 12 = 60,000.00):
        computing stops naming D12."""
        self.year_history(self.ana, 60000.0)
        slip = self.christmas(self.ana, inputs={"DO_NAV_EXTRA": 30000.0}, compute=False)
        self.assertIn("D12", self.compute_error(slip))

    def test_b09_exempt(self):
        """B9, D12 ``exento``: all exempt, net 90,000.00, and Ana's December
        regular payslip has ISR 3,486.65, net 52,967.35."""
        self.year_history(self.ana, 60000.0)
        self.use("D12", "exento")
        slip = self.christmas(self.ana, inputs={"DO_NAV_EXTRA": 30000.0})
        self.assertAmounts(
            slip,
            {
                "DO_NAV": 60000.00,
                "DO_NAV_EXTRA": 30000.00,
                "DO_NAV_GRAV": None,
                "DO_ISR": None,
                "DO_NETO": 90000.00,
            },
        )
        [parts] = self.messages(slip, "N-I3")
        self.assertIn("90,000.00", parts)
        self.assertIn("0.00", parts)
        self.assertEqual(slip.l10n_do_exempt_income, {"01": 90000.0})
        slip.action_payslip_done()
        december = self._december()
        self.assertAmounts(december, {"DO_ISR": 3486.65, "DO_NETO": 52967.35})

    def test_b09_exempt_up_to_one_twelfth(self):
        """B9, D12 ``exento_hasta_doceava``: N-I3 shows exempt 60,000.00 and
        taxable 30,000.00; the Christmas payslip withholds ISR 0.00 (the month
        so far: 30,000.00 × 12 is below the exempt amount), net 90,000.00; the
        December regular payslip then withholds ISR 10,196.44 with D6
        ``anualizar_todo`` (net 46,257.56) or 9,486.65 with D6 ``marginal``
        (net 46,967.35)."""
        self.year_history(self.ana, 60000.0)
        self.use("D12", "exento_hasta_doceava")
        slip = self.christmas(self.ana, inputs={"DO_NAV_EXTRA": 30000.0})
        self.assertAmounts(
            slip,
            {
                "DO_NAV": 60000.00,
                "DO_NAV_EXTRA": None,
                "DO_NAV_GRAV": 30000.00,
                "DO_ISR": None,
                "DO_SFS": None,
                "DO_NETO": 90000.00,
            },
        )
        [parts] = self.messages(slip, "N-I3")
        self.assertIn("60,000.00", parts)
        self.assertIn("30,000.00", parts)
        self.assertAlmostEqual(slip.l10n_do_christmas_exempt, 60000.00, places=2)
        self.assertAlmostEqual(slip.l10n_do_christmas_taxable, 30000.00, places=2)
        self.assertEqual(slip.l10n_do_exempt_income, {"01": 60000.0})
        self.assertAlmostEqual(slip.l10n_do_other_pay_total, 30000.00, places=2)
        slip.action_payslip_done()
        december = self._december()
        self.assertAmounts(
            december,
            {
                "DO_SFS": 1824.00,
                "DO_AFP": 1722.00,
                "DO_ISR": 10196.44,
                "DO_NETO": 46257.56,
            },
        )
        self.use("D6", "marginal")
        december.compute_sheet()
        self.assertAmounts(december, {"DO_ISR": 9486.65, "DO_NETO": 46967.35})


@tagged("post_install", "-at_install")
class TestChristmasLeavers(DoChristmasDocumentMixin, DoChristmasCase):
    """R26, R27 and D13: who the December run pays (B11)."""

    def _luis_leaves(self):
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        self.leaves_on(self.luis, D(2026, 9, 30))
        september = self.payslip(self.luis, 2026, 9)
        september.action_payslip_done()

    def _run(self):
        return self.env["hr.payslip.run"].create(
            {
                "name": "Navidad 2026",
                "l10n_do_christmas": True,
                "l10n_do_christmas_year": 2026,
                "l10n_do_pay_date": PAY_DATE,
                "journal_id": self.journal.id,
                "company_id": self.company.id,
            }
        )

    def test_b11_in_december(self):
        """B11 (R27, D13 ``en_diciembre``): Luis leaves on 2026-09-30; the
        statement shows 9,375.00 and the run "Navidad 2026" includes him with
        9,375.00, nothing projected."""
        self._luis_leaves()
        self.use("D13", "en_diciembre")
        self.assertIn("9,375.00", self.statement(self.luis))
        run = self._run()
        self.assertIn(self.luis, run._l10n_do_christmas_candidates())
        run.action_l10n_do_christmas_add(self.luis)
        slip = self.slip_of(run, self.luis)
        self.assertAmounts(slip, {"DO_NAV": 9375.00, "DO_NETO": 9375.00})
        self.assertFalse(slip.l10n_do_christmas_projected)
        self.assertFalse(self.messages(slip, "N-I2"))

    def test_b11_with_the_settlement(self):
        """B11 (R27, D13 ``con_liquidacion``): the run leaves Luis out."""
        self._luis_leaves()
        run = self._run()
        self.assertNotIn(self.luis, run._l10n_do_christmas_candidates())

    def test_r26_candidates(self):
        """R26: the run adds the employees with ordinary salary in the year who
        have no confirmed Christmas payslip for it; adding again adds no one
        twice; those employed only in other years are left out."""
        self.year_history(self.ana, 60000.0)
        self.christmas(self.ana).action_payslip_done()
        self.leaves_on(self.hugo, D(2025, 12, 31))
        run = self._run()
        candidates = run._l10n_do_christmas_candidates()
        self.assertNotIn(self.ana, candidates)
        self.assertNotIn(self.hugo, candidates)
        self.assertIn(self.gerardo, candidates)
        self.assertIn(self.eva, candidates)
        self.year_history(self.eva, 47660.0)
        run.action_l10n_do_christmas_add(self.eva)
        self.assertNotIn(self.eva, run._l10n_do_christmas_candidates())

    def test_r26_failed_computation_stays_draft(self):
        """R26, R2: an employee whose ordinary salary of a month is missing
        stays in draft, with the message, and the others are computed and
        confirmed."""
        self.year_history(self.ana, 60000.0)
        run = self._run()
        action = run.action_l10n_do_christmas_add(self.ana | self.eva)
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("Eva Turnos Rosario", action["params"]["message"])
        eva = self.slip_of(run, self.eva)
        self.assertEqual(eva.state, "draft")
        self.assertFalse(eva.line_ids)
        run.action_l10n_do_confirm()
        self.assertEqual(self.slip_of(run, self.ana).state, "done")
        self.assertEqual(eva.state, "draft")
