# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The check that shows when this module is no longer needed (readme/DESCRIPTION.md).

Each test runs released payroll's own code, with this module's corrections switched
off, and asserts that the defect is still there. When OCA releases payroll with the
fix, the test of that fix fails: remove the correction (and the test). When all
three fail, uninstall the module and delete it."""

from datetime import date

from lxml import etree

from odoo.tests import tagged
from odoo.tools.misc import file_path

from ..hooks import SHIPPED
from ..models.hr_payslip import OFF
from .common import PayrollFixCase


@tagged("post_install", "-at_install")
class TestStillNeeded(PayrollFixCase):
    def _upstream_lines(self, version):
        return self._lines(
            self.env["hr.payslip"]
            .with_context(**{OFF: True})
            .get_worked_day_lines(version, date(2026, 6, 1), date(2026, 6, 30))
        )

    def test_pr_345_still_needed(self):
        """OCA/payroll issue #344, PR #345: released payroll gives a company-wide
        holiday no code."""
        self._company_holiday(date(2026, 6, 4))
        lines = (
            self.env["hr.payslip"]
            .with_context(**{OFF: True})
            .get_worked_day_lines(self.version, date(2026, 6, 1), date(2026, 6, 30))
        )
        self.assertIn(False, [line["code"] for line in lines])

    def test_pr_336_still_needed(self):
        """OCA/payroll issue #335, PR #336: released payroll ships the payslip
        template with the record's default recipients, which a payslip does not
        have, and a sender with no fallback."""
        data = etree.parse(file_path("payroll/wizard/hr_payroll_send_email.xml"))
        record = data.find(".//record[@id='mail_template_hr_payslip']")
        names = {field.get("name"): field for field in record.iter("field")}
        self.assertNotIn("use_default_to", names)
        self.assertEqual(names["email_from"].text, SHIPPED["email_from"])
        # With the template as shipped, the email has no recipient.
        self.env.ref("payroll.mail_template_hr_payslip").write(SHIPPED)
        payslip = self.env["hr.payslip"].create(
            {
                "employee_id": self.ana.id,
                "contract_id": self.version.id,
                "struct_id": self.structure.id,
                "date_from": date(2026, 3, 1),
                "date_to": date(2026, 3, 31),
            }
        )
        mail = self._send_payslip(payslip, self.env.user)
        self.assertFalse(mail.recipient_ids)
        self.assertFalse(mail.email_to)

    def test_pr_330_still_needed(self):
        """OCA/payroll PR #330: released payroll counts worked days after the end
        of the employment version."""
        self.version.contract_date_end = date(2026, 6, 10)
        self.assertEqual(
            self._upstream_lines(self.version)["WORK100"]["number_of_days"], 22.0
        )

    def test_refund_company_still_needed(self):
        """Issue #340: released payroll copies a payslip to refund it without
        its company, so the refund takes the company the user is working in."""
        self.assertFalse(self.env["hr.payslip"]._fields["company_id"].copy)
        other = self.env["res.company"].create({"name": "Otra Prueba SRL"})
        self.env.user.company_ids |= other
        if "account.journal" in self.env:
            # account_payment_base_oca, when installed, wants a bank journal.
            self.env["account.journal"].create(
                {
                    "name": "Banco de la otra empresa",
                    "code": "BNKB",
                    "type": "bank",
                    "company_id": other.id,
                }
            )
        values = {
            "employee_id": self.ana.id,
            "company_id": self.company.id,
            "contract_id": self.version.id,
            "struct_id": self.structure.id,
            "date_from": date(2026, 3, 1),
            "date_to": date(2026, 3, 31),
        }
        payslip = self.env["hr.payslip"].create(values)
        payslip.compute_sheet()
        payslip.action_payslip_done()
        payslip.with_context(
            allowed_company_ids=[other.id, self.company.id], **{OFF: True}
        ).refund_sheet()
        self.assertEqual(payslip.refunded_id.company_id, other)
