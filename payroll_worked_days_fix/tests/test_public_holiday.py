# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #239 part 2.1, survey H1 and acceptance test 7 (OCA/payroll issue #344,
PR #345): a payslip whose period has a company-wide holiday computes."""

from datetime import date

from odoo.tests import Form, tagged

from .common import PayrollFixCase


@tagged("post_install", "-at_install")
class TestPublicHoliday(PayrollFixCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._company_holiday(date(2026, 6, 4))

    def test_h1_holiday_line_values(self):
        """H1: the holiday gives a worked-days line with code GLOBAL and sequence
        5; it is not counted as a worked day (one day and 8 hours less than the 22
        days of the June 2026 schedule)."""
        lines = self.env["hr.payslip"].get_worked_day_lines(
            self.version, date(2026, 6, 1), date(2026, 6, 30)
        )
        by_code = self._lines(lines)
        self.assertEqual(set(by_code), {"WORK100", "GLOBAL"})
        self.assertEqual(by_code["GLOBAL"]["sequence"], 5)
        self.assertEqual(by_code["GLOBAL"]["number_of_days"], -1.0)
        self.assertEqual(by_code["GLOBAL"]["number_of_hours"], -8.0)
        self.assertEqual(by_code["WORK100"]["number_of_days"], 22.0)
        self.assertEqual(
            by_code["WORK100"]["number_of_days"] + by_code["GLOBAL"]["number_of_days"],
            21.0,
        )

    def test_h1_payslip_form_computes(self):
        """H1, acceptance test 7: a payslip for Ana for June 2026, entered as in
        the payslip form, fills its worked days, saves and computes."""
        Payslip = self.env["hr.payslip"].with_context(
            default_date_from=date(2026, 6, 1), default_date_to=date(2026, 6, 30)
        )
        with Form(Payslip) as form:
            form.employee_id = self.ana
        payslip = form.record
        global_line = payslip.worked_days_line_ids.filtered(
            lambda line: line.code == "GLOBAL"
        )
        self.assertEqual(len(global_line), 1)
        self.assertEqual(global_line.sequence, 5)
        payslip.compute_sheet()
        self.assertEqual(payslip.state, "verify")
        self.assertEqual(
            payslip.line_ids.filtered(lambda line: line.code == "BASIC").total, 60000
        )

    def test_h1_batch_computes(self):
        """H1: generating the payslip from a batch, as the batch wizard does, also
        stores the holiday line."""
        values = self.env["hr.payslip"].get_payslip_vals(
            date(2026, 6, 1), date(2026, 6, 30), self.ana.id
        )["value"]
        payslip = self.env["hr.payslip"].create(
            {
                "employee_id": self.ana.id,
                "date_from": date(2026, 6, 1),
                "date_to": date(2026, 6, 30),
                "contract_id": values["contract_id"],
                "struct_id": values["struct_id"],
                "worked_days_line_ids": [
                    (0, 0, line) for line in values["worked_days_line_ids"]
                ],
            }
        )
        self.assertIn("GLOBAL", payslip.worked_days_line_ids.mapped("code"))
