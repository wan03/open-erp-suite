# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F9 of specs/l10n_do_payroll_filings.md: payroll register, year to
date, employer cost and headcount (R73-R76, R80); acceptance tests 36 to 39,
and the rule that a report never shows a payslip its reader may not open,
totals included."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import D, ReportCase

REGISTER_36 = {
    "DO_BRUTO": 360000.00,
    "DO_SFS": 8883.79,
    "DO_AFP": 10332.00,
    "DO_ISR": 63152.14,
    "DO_NETO": 277632.07,
    "DO_SFS_PAT": 20719.11,
    "DO_AFP_PAT": 25560.00,
    "DO_SRL": 1681.81,
    "DO_INFOTEP": 3600.00,
    "DO_COSTO_PAT": 51560.92,
}


@tagged("post_install", "-at_install")
class TestRegister(ReportCase):
    def test_36_register_of_a_run(self):
        """Test 36 (R73): the register of the run "Nómina marzo 2026" of Ana
        and Bruno has the totals of H3's test 37, on screen, in the PDF and
        in the spreadsheet. H3's fixtures have no other withholding agent for
        Bruno: this test removes the row the TSS files' fixtures add."""
        self.bruno.l10n_do_withholding_agent_ids.unlink()
        run = self.march_run()
        report = self.report("register", register_scope="run", run_id=run.id)
        table = self.table(report)
        self.assertEqual(
            [row["employee"] for row in table["rows"]],
            ["Ana Ficticia Pérez", "Bruno Inventado Gómez"],
        )
        self.assertEqual(
            [row["department"] for row in table["rows"]], ["Ventas", "Administración"]
        )
        self.assertEqual(table["rows"][0]["document"], "99900000011")
        for code, amount in REGISTER_36.items():
            with self.subTest(code=code):
                self.assertAlmostEqual(table["total"][code], amount, places=2)
        keys = [key for key, _label, _kind in table["columns"]]
        # Grouped under earnings, deductions and employer contributions, in
        # rule sequence; only rules with an amount.
        self.assertLess(keys.index("DO_SAL"), keys.index("DO_BRUTO"))
        self.assertLess(keys.index("DO_BRUTO"), keys.index("DO_SFS"))
        self.assertLess(keys.index("DO_ISR"), keys.index("DO_SFS_PAT"))
        self.assertEqual(keys[-2:], ["DO_NETO", "DO_COSTO_PAT"])
        self.assertNotIn("DO_COM", keys)
        self.assertEqual(
            [label for label, _span in table["groups"]][1:4],
            ["Devengado", "Descuentos", "Aportes del empleador"],
        )

        # The spreadsheet has the same totals row.
        rows = self.xlsx_rows(report._l10n_do_xlsx())
        header = next(row for row in rows if row[0] == "Empleado")
        total = next(row for row in rows if str(row[0]).startswith("Total"))
        for code, amount in REGISTER_36.items():
            label = next(lbl for key, lbl, _kind in table["columns"] if key == code)
            self.assertAlmostEqual(total[header.index(label)], amount, places=2)

        # The PDF (HTML while testing) and the screen show the same totals.
        report.action_show()
        self.assertIn("51,560.92", str(report.html))
        html, _kind = self.env["ir.actions.report"]._render_qweb_pdf(
            "l10n_do_payroll_reports.action_report_payroll_report", report.ids
        )
        self.assertIn(b"277,632.07", html)

    def test_r73_register_of_a_month(self):
        """R73: the register of a period lists every payslip in force of the
        month; a refunded one and its refund are not."""
        slips = self.march()
        self.reverse_ana(slips)
        report = self.report("register", month="3", year=2026)
        table = self.table(report)
        self.assertEqual(len(table["rows"]), 3)
        self.assertNotIn("Ana Ficticia Pérez", [r["employee"] for r in table["rows"]])

    def reverse_ana(self, slips):
        ana = slips.filtered(lambda p: p.employee_id == self.ana)
        wizard = (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip", active_id=ana.id)
            .create({"reason": "Prueba"})
        )
        wizard.action_reverse()


@tagged("post_install", "-at_install")
class TestYearToDate(ReportCase):
    def test_37_year_to_date(self):
        """Test 37 (R74): Ana's January to March 2026 payslips give gross
        180,000.00, SFS 5,472.00, AFP 5,166.00, ISR 10,459.95 and net
        158,902.05 for the year to date."""
        for month in (1, 2, 3):
            self.confirm(self.ana, 2026, month)
        report = self.report(
            "ytd", month="3", year=2026, employee_ids=[(6, 0, self.ana.ids)]
        )
        tables = report._l10n_do_tables()
        self.assertEqual(len(tables), 1)
        table = tables[0]
        self.assertEqual(
            [row["month"] for row in table["rows"]], ["01/2026", "02/2026", "03/2026"]
        )
        total = table["total"]
        self.assertEqual(
            (total["gross"], total["sfs"], total["afp"], total["isr"], total["net"]),
            (180000.00, 5472.00, 5166.00, 10459.95, 158902.05),
        )
        self.assertEqual(total["base_tss"], 180000.00)
        self.assertEqual(total["month"], "Acumulado del año")
        # Up to February only.
        report.month = "2"
        self.assertEqual(self.table(report)["total"]["gross"], 120000.00)


@tagged("post_install", "-at_install")
class TestEmployerCost(ReportCase):
    def test_38_cost_by_department(self):
        """Test 38 (R75): March 2026, Ana and Bruno: Ventas 69,774.00 (one
        employee), Administración 341,786.92 (one), total 411,560.92."""
        self.confirm(self.ana, 2026, 3)
        self.confirm(self.bruno, 2026, 3)
        report = self.report(
            "cost", month_from="3", year_from=2026, month="3", year=2026
        )
        table = self.table(report)
        rows = {row["department"]: row for row in table["rows"]}
        self.assertEqual(
            (rows["Ventas"]["cost"], rows["Ventas"]["employees"]), (69774.00, 1)
        )
        self.assertEqual(
            (rows["Administración"]["cost"], rows["Administración"]["employees"]),
            (341786.92, 1),
        )
        self.assertEqual(
            (table["total"]["cost"], table["total"]["employees"]), (411560.92, 2)
        )
        self.assertEqual(table["total"]["contributions"], 51560.92)

    def test_r75_no_department(self):
        """R75: a payslip whose version has no department is «Sin
        departamento»."""
        self.confirm(self.frank, 2026, 3)
        report = self.report(
            "cost", month_from="1", year_from=2026, month="3", year=2026
        )
        self.assertEqual(
            [row["department"] for row in self.table(report)["rows"]],
            ["Sin departamento"],
        )


@tagged("post_install", "-at_install")
class TestHeadcount(ReportCase):
    def test_39_headcount(self):
        """Test 39 (R76): on 2026-03-31, Ventas 2 and Administración 1, no
        hire and no exit; on 2026-04-30 with test 14's data, Elena's hire
        and Bruno's exit."""
        report = self.report("headcount", date=D(2026, 3, 31))
        people, moves = report._l10n_do_tables()
        rows = {row["department"]: row for row in people["rows"]}
        self.assertEqual(rows["Ventas"]["total"], 2)
        self.assertEqual(rows["Administración"]["total"], 1)
        self.assertEqual(rows["Sin departamento"]["total"], 1, "Frank")
        self.assertEqual(rows["Ventas"]["female"], 0)
        self.assertEqual(moves["rows"], [])
        self.assertEqual(moves["total"]["move"], "Ingresos: 0. Salidas: 0.")

        self.carla.version_id.sex = "female"
        elena = self._employee(
            "Elena Nueva Ruiz",
            45000.0,
            "99900000078",
            department=self.ventas,
            start=D(2026, 4, 1),
        )
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 66000.0})
        self.bruno.version_id.contract_date_end = D(2026, 4, 30)
        report.date = D(2026, 4, 30)
        people, moves = report._l10n_do_tables()
        rows = {row["department"]: row for row in people["rows"]}
        self.assertEqual((rows["Ventas"]["total"], rows["Ventas"]["female"]), (3, 1))
        self.assertEqual(
            [(row["move"], row["employee"], row["date"]) for row in moves["rows"]],
            [
                ("Ingreso", elena.name, "01/04/2026"),
                ("Salida", "Bruno Inventado Gómez", "30/04/2026"),
            ],
        )
        self.assertEqual(moves["total"]["move"], "Ingresos: 1. Salidas: 1.")

    def test_r76_contract_types(self):
        """R76: the headcount is split by contract type."""
        indefinite = self.env["hr.contract.type"].create({"name": "Indefinido"})
        (self.ana | self.carla).version_id.contract_type_id = indefinite
        people = self.table(self.report("headcount", date=D(2026, 3, 31)))
        rows = {row["department"]: row for row in people["rows"]}
        self.assertEqual(rows["Ventas"]["type:Indefinido"], 2)
        self.assertEqual(rows["Administración"]["type:Sin tipo de contrato"], 1)


@tagged("post_install", "-at_install")
class TestWhoSeesWhat(ReportCase):
    """R80 and the issue's rule: a report never shows a payslip its reader may
    not open, totals included. The payroll officer manages Ventas, so OCA's
    rules show them the payslips of Ventas and of employees without a
    department, and not Bruno's (Administración)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._officer_manages_ventas()

    def test_r80_register_officer_one_department(self):
        slips = self.march()
        bruno = slips.filtered(lambda p: p.employee_id == self.bruno)
        self.assertFalse(
            self.env["hr.payslip"]
            .with_user(self.officer)
            .search([("id", "=", bruno.id)])
        )
        everything = self.table(self.report("register", month="3", year=2026))
        mine = self.table(
            self.report("register", user=self.officer, month="3", year=2026)
        )
        seen = [row["employee"] for row in mine["rows"]]
        self.assertEqual(
            seen, ["Ana Ficticia Pérez", "Carla Ejemplo Díaz", "Frank Extranjero Lima"]
        )
        others = [r for r in everything["rows"] if r["employee"] in seen]
        for code in ("DO_BRUTO", "DO_NETO", "DO_COSTO_PAT", "DO_ISR"):
            self.assertAlmostEqual(
                mine["total"][code], sum(r.get(code, 0.0) for r in others), places=2
            )
        self.assertLess(mine["total"]["DO_BRUTO"], everything["total"]["DO_BRUTO"])
        self.assertEqual(
            everything["total"]["DO_BRUTO"] - 300000.0, mine["total"]["DO_BRUTO"]
        )
        report = self.report("register", user=self.officer, month="3", year=2026)
        report.action_show()
        self.assertNotIn("Bruno", str(report.html))
        self.assertNotIn("Bruno", str(self.xlsx_rows(report._l10n_do_xlsx())))

    def test_r80_year_to_date_and_cost_officer(self):
        self.march()
        ytd = self.report(
            "ytd",
            user=self.officer,
            month="3",
            year=2026,
            employee_ids=[(6, 0, (self.ana | self.bruno).ids)],
        )
        self.assertEqual(
            [table["title"] for table in ytd._l10n_do_tables()],
            ["Acumulado 2026: Ana Ficticia Pérez"],
        )
        cost = self.table(
            self.report(
                "cost",
                user=self.officer,
                month_from="3",
                year_from=2026,
                month="3",
                year=2026,
            )
        )
        self.assertEqual(
            [row["department"] for row in cost["rows"]], ["Sin departamento", "Ventas"]
        )
        self.assertEqual(cost["total"]["employees"], 3)
        self.assertEqual(
            cost["total"]["cost"], sum(row["cost"] for row in cost["rows"])
        )

    def test_r80_headcount_officer(self):
        people, _moves = self.report(
            "headcount", user=self.officer, date=D(2026, 3, 31)
        )._l10n_do_tables()
        self.assertEqual(
            [row["department"] for row in people["rows"]],
            ["Sin departamento", "Ventas"],
        )
        self.assertEqual(people["total"]["total"], 3)

    def test_r80_only_payroll_users(self):
        """R80, R13: the HR user and the accountant cannot run a report."""
        for user in (self.hr_user, self.accountant):
            with self.assertRaises(AccessError):
                self.report("register", user=user, month="3", year=2026)

    def test_r2_dominican_companies_only(self):
        """R2: a report for a company outside the Dominican Republic is
        refused with the payroll's message D-E1."""
        other = self._other_company(
            "Otra Empresa de Prueba",
            country_id=self.env.ref("base.us").id,
            currency_id=self.env.ref("base.USD").id,
        )
        self.env.user.company_ids |= other
        report = self.Report.with_context(
            allowed_company_ids=[self.company.id, other.id]
        ).create(
            {
                "report_type": "register",
                "company_id": other.id,
                "month": "3",
                "year": 2026,
            }
        )
        with self.assertRaises(UserError):
            report.action_show()
