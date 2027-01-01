# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F10 of specs/l10n_do_payroll_filings.md: the ISR checks against DGII's
IR-3 and IR-13 and the IR-4 amounts typed (R77-R79); acceptance tests 40 to
42, and the rule that a check never shows a payslip its reader may not open,
totals included."""

from odoo.tests import Form, tagged

from .common import D, ReportCase


class CheckCase(ReportCase):
    def present(self, filing):
        """The payroll manager marks the document presented in SUIR."""
        action = filing.with_user(self.manager).action_mark_presented()
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(self.manager)
            .with_context(**action["context"])
        )
        wizard.date = filing.date_to
        wizard.reference = f"SUIR-{filing.id}"
        wizard.save().action_confirm()
        self.assertEqual(filing.state, "presented")
        return filing

    def reverse(self, payslip):
        """H3's «Reversar» (its R79), by the payroll manager."""
        wizard = (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip", active_id=payslip.id)
            .create({"reason": "Comisión omitida"})
        )
        wizard.action_reverse()
        return payslip.refunded_id

    def ir3(self, user=None, month=3, year=2026):
        """The IR-3 check of the month, shown, and its printed table."""
        report = self.report("ir3", user=user, month=str(month), year=year)
        report.action_show()
        return report, self.table(report)

    @staticmethod
    def row(table, employee):
        rows = [row for row in table["rows"] if row["employee"] == employee.name]
        return rows[0] if rows else None

    @staticmethod
    def line(report, employee):
        return report.ir3_line_ids.filtered(lambda line: line.employee_id == employee)


@tagged("post_install", "-at_install")
class TestIr3(CheckCase):
    def test_40_ir3_check(self):
        """Test 40 (R77, R78): with test 1's AM presented, Ana's incomes per
        payroll and per file are equal and, until the officer types DGII's
        IR-4 amount, her status is «Sin IR-4»; typed, «Cuadra». Then test
        11's correction without a new file: «Diferencia»."""
        self._officer_manages_ventas()
        self.march()
        self.answers()
        self.present(self.generated())
        everything, total = self.ir3()
        self.assertEqual(total["total"]["isr_withheld"], 9682.50)
        self.assertEqual(everything.isr_withheld_total, 9682.50)
        self.assertIn("9,682.50", " ".join(total["notes"]))
        report, table = self.ir3(user=self.officer)
        ana = self.row(table, self.ana)
        self.assertEqual(
            (
                ana["payroll_income"],
                ana["file_income"],
                ana["isr_withheld"],
                ana["status"],
            ),
            (70000.00, 70000.00, 5486.65, "Sin IR-4"),
        )
        self.assertEqual(self.row(table, self.frank)["isr_withheld"], 4195.85)
        line = self.line(report, self.ana)
        self.assertEqual(line.status, "no_ir4")
        line.ir4_amount = 5486.65
        self.assertEqual((line.status, line.ir4_difference), ("matches", 0.0))
        _report, table = self.ir3(user=self.officer)
        self.assertEqual(self.row(table, self.ana)["status"], "Cuadra")
        self.assertEqual(self.row(table, self.ana)["ir4_amount"], 5486.65)
        # Test 11's correction, without a new TSS file.
        old = self.env["hr.payslip"].search(
            [("employee_id", "=", self.ana.id), ("state", "=", "done")]
        )
        self.reverse(old)
        self.confirm(self.ana, 2026, 3, {"DO_COM": 10000.0, "DO_INC": 10000.0})
        report, table = self.ir3(user=self.officer)
        ana = self.row(table, self.ana)
        self.assertEqual(
            (ana["payroll_income"], ana["file_income"], ana["status"]),
            (80000.00, 70000.00, "Diferencia"),
        )
        self.assertIn("corrija con un AR o una RT", ana["note"])
        self.assertEqual(self.line(report, self.ana).status, "difference")

    def test_41_ir18_credit(self):
        """Test 41 (R77): H3's test 28 offset: an education credit applied to
        Ana's March payslip gives «Crédito IR-18» and the credit."""
        self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": self.ana.id,
                "credit_type": "gastos_educativos_ir18",
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "PRUEBA-1",
            }
        )
        self._record_answer("D8", "compensar", D(2026, 1, 1))
        self.confirm(self.ana, 2026, 3)
        self.answers()
        self.generated()
        report, table = self.ir3()
        ana = self.row(table, self.ana)
        self.assertEqual(
            (ana["credit_ir18"], ana["isr_withheld"], ana["status"]),
            (3486.65, 0.0, "Crédito IR-18"),
        )
        self.assertEqual(self.line(report, self.ana).status, "credit_ir18")

    def test_r77_no_file(self):
        """R77: a month with payslips and no TSS document is «Sin archivo»."""
        self.confirm(self.ana, 2026, 3)
        report, table = self.ir3()
        ana = self.row(table, self.ana)
        self.assertEqual(
            (ana["payroll_income"], ana["file_income"], ana["status"]),
            (60000.00, None, "Sin archivo"),
        )
        self.assertFalse(self.line(report, self.ana).has_file)

    def test_r77_rt_after_am_replaces_isr(self):
        """R77: an RT made after the AM is the reference for the ISR fields;
        a generated document serves when none is presented."""
        old = self.march().filtered(lambda p: p.employee_id == self.ana)
        self.answers()
        self.generated()
        self.reverse(old)
        self.confirm(self.ana, 2026, 3, {"DO_COM": 10000.0, "DO_INC": 10000.0})
        self.assertEqual(self.row(self.ir3()[1], self.ana)["status"], "Diferencia")
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        rt.action_generate()
        ana = self.row(self.ir3()[1], self.ana)
        self.assertEqual(
            (ana["payroll_income"], ana["file_income"], ana["status"]),
            (80000.00, 80000.00, "Sin IR-4"),
        )

    def test_r78_ir4_kept_with_history(self):
        """R78: the IR-4 amount is kept per company, month and employee, with
        who typed it and when; a change keeps the previous value in the
        chatter."""
        self._officer_manages_ventas()
        self.march()
        self.answers()
        self.generated()
        report, _table = self.ir3(user=self.officer)
        self.line(report, self.ana).ir4_amount = 5000.0
        Ir4 = self.env["l10n_do.payroll.ir4"]
        record = Ir4.search(
            [
                ("company_id", "=", self.company.id),
                ("month", "=", D(2026, 3, 1)),
                ("employee_id", "=", self.ana.id),
            ]
        )
        self.assertEqual((record.amount, record.typed_by_id), (5000.0, self.officer))
        self.assertTrue(record.typed_at)
        self.assertEqual(self.line(report, self.ana).status, "difference")
        report, _table = self.ir3(user=self.officer)
        self.assertEqual(self.line(report, self.ana).ir4_amount, 5000.0)
        self.line(report, self.ana).ir4_amount = 5486.65
        self.assertEqual(len(Ir4.search([("employee_id", "=", self.ana.id)])), 1)
        self.assertEqual(record.amount, 5486.65)
        bodies = " ".join(record.with_context(lang="es_DO").message_ids.mapped("body"))
        self.assertIn("5,000.00", bodies)
        self.assertIn("5,486.65", bodies)
        self.assertIn("IR-4", bodies)

    def test_r80_ir3_officer_one_department(self):
        """The officer who sees Ventas does not see Bruno's row, and the
        month's total ISR is that of the payslips the officer may open."""
        self._officer_manages_ventas()
        self.march()
        self.answers()
        self.generated()
        everything = self.ir3()[1]
        report, mine = self.ir3(user=self.officer)
        self.assertIsNotNone(self.row(everything, self.bruno))
        self.assertIsNone(self.row(mine, self.bruno))
        self.assertNotIn(self.bruno, report.ir3_line_ids.employee_id)
        seen = [row["employee"] for row in mine["rows"]]
        self.assertEqual(
            mine["total"]["isr_withheld"],
            round(
                sum(
                    row["isr_withheld"]
                    for row in everything["rows"]
                    if row["employee"] in seen
                ),
                2,
            ),
        )
        self.assertNotIn("Bruno", str(self.xlsx_rows(report._l10n_do_xlsx())))


@tagged("post_install", "-at_install")
class TestIr13(CheckCase):
    def test_42_ir13_year(self):
        """Test 42 (R79): Ana's January to March 2026 payslips, with AMs
        presented for January and March only: February is «Sin archivo», and
        the year's taxable income is 180,000.00 per payroll and 120,000.00 per
        files."""
        for month in (1, 2, 3):
            self.confirm(self.ana, 2026, month)
        self.answers()
        self.present(self.generated(month=1))
        self.present(self.generated(month=3))
        report = self.report("ir13", year=2026)
        table = self.table(report)
        ana = self.row(table, self.ana)
        self.assertEqual(
            (ana["m1"], ana["m2"], ana["m3"]), ("Sin IR-4", "Sin archivo", "Sin IR-4")
        )
        self.assertNotIn("m4", ana)
        self.assertEqual(
            (ana["payroll_income"], ana["file_income"]), (180000.00, 120000.00)
        )
        self.assertIn("Sin archivo", " ".join(table["notes"]))
        report.action_show()
        self.assertIn("Sin archivo", str(report.html))

    def test_r80_ir13_officer_one_department(self):
        self._officer_manages_ventas()
        for employee in (self.ana, self.bruno):
            self.confirm(employee, 2026, 3)
        mine = self.table(self.report("ir13", user=self.officer, year=2026))
        self.assertEqual(
            [row["employee"] for row in mine["rows"]], ["Ana Ficticia Pérez"]
        )
        self.assertEqual(mine["total"]["payroll_income"], 60000.00)
