# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The profit sharing run of specs/l10n_do_payroll_filings.md (R54-R65),
acceptance tests 22-29 and 35."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import P_E4, ProfitSharingCase


@tagged("post_install", "-at_install")
class TestRun(ProfitSharingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._gabriela()

    def assertLine(self, run, employee, expected):
        line = self.line_of(run, employee)
        self.assertEqual(len(line), 1, employee.name)
        for field, value in expected.items():
            with self.subTest(employee=employee.name, field=field):
                if isinstance(value, float):
                    self.assertAlmostEqual(line[field], value, places=2)
                else:
                    self.assertEqual(line[field], value)

    def test_22_caps_paid_in_full(self):
        """Test 22 (R54-R57, R64): the pool is 10 % of the profit; each worker
        employed the whole year with a year or more gets the daily salary of
        DP1 times 45 or 60 days as cap; the pool covers the caps, so each gets
        the cap; the INFOTEP 0.5 % of each share is shown."""
        self.answers(DP1="salario_vigente")
        run = self.new_run(profit=5000000.0)
        self.assertEqual(run.state, "computed")
        self.assertAlmostEqual(run.amount_to_share, 500000.0, places=2)
        self.assertEqual(run.line_ids.employee_id, self.ana | self.gabriela)
        self.assertLine(
            run,
            self.ana,
            {
                "service_start": D(2025, 1, 1),
                "service_date": D(2026, 12, 31),
                "service_years": 2,
                "days": 45,
                "whole_year": True,
                "cap": 113302.56,
                "share": 113302.56,
                "infotep": 566.51,
            },
        )
        self.assertLine(
            run,
            self.gabriela,
            {
                "service_start": D(2022, 6, 1),
                "service_years": 4,
                "days": 60,
                "whole_year": True,
                "cap": 75535.04,
                "share": 75535.04,
                "infotep": 377.68,
            },
        )
        self.assertAlmostEqual(
            self.line_of(run, self.ana).daily_salary, 60000.0 / 23.83, places=6
        )
        self.assertFalse(self.checks(run, "P-W2"))
        self.assertEqual(
            sorted(run.decision_ids.mapped("code")), ["DP1", "DP2", "DP3"]
        )

    def test_23_pool_below_the_caps(self):
        """Test 23 (R57): when the pool does not cover the caps, each share is
        cap × pool ÷ sum of caps; nothing is left over, so no P-W2."""
        self.answers(DP1="salario_vigente")
        run = self.new_run(profit=1000000.0)
        self.assertAlmostEqual(run.amount_to_share, 100000.0, places=2)
        self.assertLine(run, self.ana, {"share": 60000.0, "cap": 113302.56})
        self.assertLine(run, self.gabriela, {"share": 40000.0, "cap": 75535.04})
        self.assertFalse(self.checks(run, "P-W2"))

    def test_24_leavers_and_new_workers(self):
        """Test 24 (R56, R64): a worker who left (Hugo, 3 years or more) and
        one with less than a year (Irene) get the ordinary salary of the
        year ÷ 12 ÷ 23.83 × days; a temporary worker (Jorge) is not listed;
        the shares add up to the pool to the cent."""
        self._hugo()
        self._irene()
        self._jorge()
        self.answers(DP1="salario_vigente")
        self.confirm_months(self.hugo, 2026, range(1, 7))
        self.confirm_months(self.irene, 2026, range(7, 13))
        run = self.new_run(profit=1500000.0)
        self.assertAlmostEqual(run.amount_to_share, 150000.0, places=2)
        self.assertEqual(
            run.line_ids.employee_id,
            self.ana | self.gabriela | self.hugo | self.irene,
        )
        self.assertLine(
            run,
            self.hugo,
            {
                "service_date": D(2026, 6, 30),
                "service_years": 6,
                "days": 60,
                "whole_year": False,
                "ordinary_salary": 270000.0,
                "cap": 56651.28,
                "share": 30405.41,
            },
        )
        self.assertLine(
            run,
            self.irene,
            {
                "service_start": D(2026, 7, 1),
                "service_years": 0,
                "days": 45,
                "whole_year": False,
                "ordinary_salary": 216000.0,
                "cap": 33990.77,
                "share": 18243.24,
            },
        )
        self.assertLine(run, self.ana, {"share": 60810.81})
        self.assertLine(run, self.gabriela, {"share": 40540.54})
        self.assertAlmostEqual(run.total_cap, 279479.65, places=2)
        self.assertAlmostEqual(run.total_share, 150000.0, places=2)
        self.assertFalse(self.checks(run, "P-W2"))

    def test_r57_rounding_difference(self):
        """R57, P-W2: when rounding each share leaves a difference with the
        pool, no cent is moved between workers and the run says so."""
        self._luis()
        self.answers(DP1="salario_vigente")
        run = self.new_run(profit=1000001.0)
        self.assertAlmostEqual(run.amount_to_share, 100000.10, places=2)
        self.assertLine(run, self.ana, {"share": 42857.19})
        self.assertLine(run, self.gabriela, {"share": 28571.46})
        self.assertLine(run, self.luis, {"share": 28571.46})
        self.assertAlmostEqual(run.total_share, 100000.11, places=2)
        warning = self.checks(run, "P-W2")
        self.assertEqual(warning.severity, "warning")
        self.assertEqual(
            self.spanish(warning).message,
            "Por redondeo, lo repartido difiere del monto a repartir en 0.01.",
        )

    def test_25_dp1(self):
        """Test 25 (DP1): with a raise in July and every 2026 payslip
        confirmed, the daily salary is the wage in force at the close
        (salario_vigente) or the year's ordinary salary ÷ 12
        (promedio_ejercicio); without an answer, Calcular stops naming DP1."""
        self.answers()
        self.ana.create_version({"date_version": D(2026, 7, 1), "wage": 66000.0})
        self.confirm_months(self.ana, 2026, range(1, 13))
        run = self.new_run(compute=False)
        with self.assertRaises(UserError) as error:
            self.spanish(run).action_compute()
        self.assertIn("DP1", str(error.exception))
        self.assertIn(
            "Para quien trabajó todo el ejercicio y tiene un año o más de "
            "servicio, ¿qué salario diario fija el tope de la participación?",
            str(error.exception),
        )
        self.assertNotIn("DP2", str(error.exception))
        self._record_answer("DP1", "salario_vigente", D(2025, 1, 1))
        run.action_compute()
        self.assertLine(
            run,
            self.ana,
            {"ordinary_salary": 756000.0, "cap": 124632.82, "whole_year": True},
        )
        self._record_answer("DP1", "promedio_ejercicio", D(2026, 12, 1))
        run.action_compute()
        self.assertLine(run, self.ana, {"cap": 118967.69})
        self.assertEqual(
            run.decision_ids.filtered(lambda d: d.code == "DP1").option_code,
            "promedio_ejercicio",
        )

    def test_26_dp2(self):
        """Test 26 (DP2): Luis, from 2024-02-15, has 2 years at the close
        (45 days) and 3 on the payment date (60 days)."""
        self._luis()
        self.answers(DP1="salario_vigente")
        run = self.new_run()
        self.assertLine(run, self.luis, {"days": 45, "cap": 75535.04})
        self._record_answer("DP2", "pago", D(2026, 12, 1))
        run.action_compute()
        self.assertLine(
            run,
            self.luis,
            {
                "service_date": D(2027, 4, 15),
                "service_years": 3,
                "days": 60,
                "cap": 100713.39,
            },
        )

    def test_27_exempt_company(self):
        """Test 27 (R61, DP3): an exempt company's run is refused with P-E1
        naming the ground."""
        self.answers(DP1="salario_vigente")
        self._record_answer("DP3", "zona_franca", D(2026, 1, 1))
        run = self.new_run(compute=False)
        with self.assertRaises(UserError) as error:
            self.spanish(run).action_compute()
        self.assertEqual(
            str(error.exception),
            "La empresa está exceptuada de la participación en los beneficios (Sí: "
            "empresa de zona franca, desde el 01/01/2026).",
        )
        self.assertEqual(run.state, "draft")

    def test_28_refusals_and_no_profit(self):
        """Test 28 (R62 P-E2, R63 P-E3, R64 P-I1): no contract type flagged,
        no source of the profit, and a loss, which confirms as a run without
        profit sharing."""
        self.answers(DP1="salario_vigente")
        run = self.new_run(source="", compute=False)
        with self.assertRaises(UserError) as error:
            self.spanish(run).action_compute()
        self.assertEqual(
            str(error.exception),
            "Indique la fuente del beneficio neto, por ejemplo la declaración IR-2.",
        )
        flagged = self.env["hr.contract.type"].search(
            [("l10n_do_indefinite", "=", True)]
        )
        flagged.l10n_do_indefinite = False
        run.profit_source = "IR-2 2026"
        with self.assertRaises(UserError) as error:
            self.spanish(run).action_compute()
        self.assertEqual(
            str(error.exception),
            "Ningún tipo de contrato está marcado «Por tiempo indefinido (CT art. "
            "223)». Márquelos en la configuración de tipos de contrato.",
        )
        flagged.l10n_do_indefinite = True
        run.profit = -20000.0
        self.spanish(run).action_compute()
        self.assertEqual((run.amount_to_share, run.line_ids.ids), (0.0, []))
        info = self.checks(run, "P-I1")
        self.assertEqual(info.severity, "info")
        self.assertEqual(
            self.spanish(info).message,
            "El beneficio neto es cero o negativo: no hay participación que "
            "repartir.",
        )
        run.with_user(self.manager).action_confirm()
        self.assertEqual(run.state, "confirmed")
        self.assertTrue(run.no_sharing)

    def test_29_payment_deadline(self):
        """Test 29 (R58, P-W1): a payment date 121 days after the close is
        warned, naming the last day (2027-04-30); that day is not."""
        self.answers(DP1="salario_vigente")
        run = self.new_run(payment=D(2027, 5, 1))
        warning = self.checks(run, "P-W1")
        self.assertEqual(warning.severity, "warning")
        self.assertEqual(
            self.spanish(warning).message,
            "La fecha de pago 01/05/2027 pasa el plazo de 120 días después del "
            "cierre del ejercicio (30/04/2027), CT art. 224.",
        )
        run.payment_date = D(2027, 4, 30)
        self.spanish(run).action_compute()
        self.assertFalse(self.checks(run, "P-W1"))

    def test_35_confirmed_run_never_changes(self):
        """Test 35 (R65, P-E4): a confirmed run keeps its lines and decisions
        whatever changes afterwards; changing it is refused; Crear corrección
        makes a new draft linked to it. Confirming attaches the calculation."""
        self.answers(DP1="salario_vigente")
        run = self.new_run()
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            run.with_user(self.officer).action_confirm()
        run.with_user(self.manager).action_confirm()
        self.assertEqual(
            (run.state, run.confirmed_by_id), ("confirmed", self.manager)
        )
        self.assertTrue(run.report_attachment_id)
        self.assertEqual(run.report_attachment_id.res_id, run.id)
        self.assertIn(b"113,302.56", run.report_attachment_id.raw)
        before = run.line_ids.read(
            ["employee_id", "days", "daily_salary", "cap", "share", "infotep"]
        )
        # Later changes to wages, dates and decisions.
        self.ana.version_id.wage = 90000.0
        self.gabriela.version_id.contract_date_start = D(2025, 6, 1)
        self._record_answer("DP1", "promedio_ejercicio", D(2026, 1, 1))
        run.invalidate_recordset()
        run.line_ids.invalidate_recordset()
        self.assertEqual(
            run.line_ids.read(
                ["employee_id", "days", "daily_salary", "cap", "share", "infotep"]
            ),
            before,
        )
        self.assertEqual(
            run.decision_ids.filtered(lambda d: d.code == "DP1").option_code,
            "salario_vigente",
        )
        managed = run.with_user(self.manager).with_context(lang="es_DO")
        attempts = {
            "line": lambda: managed.line_ids[:1].write({"share": 1.0}),
            "run": lambda: managed.write({"profit": 1.0}),
            "compute": managed.action_compute,
            "delete": lambda: managed.line_ids[:1].unlink(),
        }
        for name, attempt in attempts.items():
            with self.subTest(attempt=name), self.assertRaises(UserError) as error:
                attempt()
            self.assertEqual(str(error.exception), P_E4)
        with self.assertRaises(UserError):
            run.with_user(self.manager).unlink()
        action = run.with_user(self.manager).action_create_correction()
        correction = self.Run.browse(action["res_id"])
        self.assertEqual(
            (correction.state, correction.corrects_id, correction.profit),
            ("draft", run, run.profit),
        )
        self.assertEqual(run.correction_ids, correction)
        correction.action_compute()
        # The correction reads the current data: DP1 is now the year's average
        # (Ana has no payslips) and Gabriela's service starts in 2025.
        self.assertLine(correction, self.ana, {"cap": 0.0})
        self.assertLine(correction, self.gabriela, {"service_years": 1, "days": 45})

    def test_r13_access(self):
        """R13: payroll officers create and compute runs but do not confirm
        them; other users cannot read them."""
        self.answers(DP1="salario_vigente")
        run = self.new_run(user=self.officer)
        self.assertEqual(run.state, "computed")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            run.with_user(self.officer).action_confirm()
        for user in (self.hr_user, self.accountant):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                run.with_user(user).check_access("read")

    def test_r2_dominican_companies_only(self):
        """R2: a run for a company outside the Dominican Republic is refused
        with the payroll's message D-E1."""
        other = self.env["res.company"].create(
            {"name": "Otra Empresa de Prueba", "country_id": self.env.ref("base.us").id}
        )
        # A second company has a bank journal (payment providers need one).
        self.env["account.chart.template"].try_loading(
            "generic_coa", other, install_demo=False
        )
        self.assertTrue(
            self.env["account.journal"].search(
                [("company_id", "=", other.id), ("type", "=", "bank")]
            )
        )
        self.env.user.company_ids |= other
        run = self.Run.with_context(allowed_company_ids=[other.id]).create(
            {
                "company_id": other.id,
                "date_from": D(2026, 1, 1),
                "date_to": D(2026, 12, 31),
                "profit": 100.0,
                "profit_source": "prueba",
                "payment_date": D(2027, 4, 15),
            }
        )
        with self.assertRaises(UserError) as error:
            run.with_context(lang="es_DO").action_compute()
        self.assertEqual(
            str(error.exception),
            "La nómina dominicana solo se calcula para empresas de República "
            "Dominicana con moneda DOP.",
        )

    def test_r62_contract_type_flag(self):
        """R62: payroll managers flag the indefinite contract types; payroll
        officers cannot; the label is in Spanish."""
        kind = self.env["hr.contract.type"].create({"name": "Por obra"})
        self.assertFalse(kind.l10n_do_indefinite)
        kind.with_user(self.manager).l10n_do_indefinite = True
        self.assertTrue(kind.l10n_do_indefinite)
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            kind.with_user(self.officer).write({"l10n_do_indefinite": False})
        self.assertEqual(
            self.spanish(kind)._fields["l10n_do_indefinite"].get_description(
                self.spanish(kind).env
            )["string"],
            "Por tiempo indefinido (CT art. 223)",
        )

    def test_r63_default_fiscal_year(self):
        """R63: a new run proposes the last closed fiscal year of the company,
        which need not be a calendar year."""
        self.company.write({"fiscalyear_last_day": 30, "fiscalyear_last_month": "6"})
        Run = self.Run.with_context(l10n_do_today=D(2027, 1, 1))
        run = Run.create(
            {"company_id": self.company.id, "profit": 1.0, "profit_source": "x"}
        )
        self.assertEqual((run.date_from, run.date_to), (D(2025, 7, 1), D(2026, 6, 30)))
        self.company.write({"fiscalyear_last_day": 31, "fiscalyear_last_month": "12"})
        run = Run.create(
            {"company_id": self.company.id, "profit": 1.0, "profit_source": "x"}
        )
        self.assertEqual((run.date_from, run.date_to), (D(2026, 1, 1), D(2026, 12, 31)))
        self.assertEqual(run.payment_date, D(2027, 4, 30))

    def test_r54_r55_r59_figures(self):
        """R54, R55, R59: the dated figures of the pool, the days and the
        INFOTEP 0.5 %, with their start dates and sources."""
        Parameter = self.env["base.time.parameter"]
        expected = {
            "DO_BONIF_PORCENTAJE": (10.0, D(1992, 5, 29), "CT art. 223"),
            "DO_BONIF_DIAS_MENOS_3": (45.0, D(1992, 5, 29), "CT art. 223"),
            "DO_BONIF_DIAS_3_O_MAS": (60.0, D(1992, 5, 29), "CT art. 223"),
            "DO_INFOTEP_BONIF": (0.5, D(1980, 1, 1), "Ley 116-80 art. 24 b"),
        }
        for code, (value, start, source) in expected.items():
            with self.subTest(code=code):
                self.assertEqual(
                    Parameter.l10n_do_get_figure(code, D(2026, 12, 31), self.company),
                    value,
                )
                version = self.version(code, start)
                self.assertEqual(version.l10n_do_source, source)
                self.assertEqual(version.l10n_do_state, "oficial")

    def test_r60_decisions(self):
        """R60: DP1-DP4 with their options in order, in Spanish, none
        answered."""
        Decision = self.env["l10n_do.payroll.decision"].with_context(lang="es_DO")
        expected = {
            "DP1": ["salario_vigente", "promedio_ejercicio"],
            "DP2": ["cierre", "pago"],
            "DP3": [
                "no",
                "agricola_industrial_3_anios",
                "agricola_capital",
                "zona_franca",
            ],
            "DP4": ["solo_participacion", "participacion_e_incentivos"],
        }
        for code, options in expected.items():
            with self.subTest(code=code):
                decision = Decision.search([("code", "=", code)])
                self.assertEqual(decision.option_ids.mapped("code"), options)
                self.assertFalse(
                    decision.answer_ids.filtered(lambda a: a.company_id == self.company)
                )
        self.assertEqual(
            Decision.search([("code", "=", "DP2")]).option_ids.mapped("name"),
            ["Al cierre del ejercicio (o a la salida)", "En la fecha de pago"],
        )
