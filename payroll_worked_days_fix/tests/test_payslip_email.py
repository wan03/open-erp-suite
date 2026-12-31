# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #239 part 2.2 (OCA/payroll issue #335, PR #336): the payslip email reaches
the employee, and its sender falls back to the user's own address."""

from datetime import date

from odoo import Command
from odoo.tests import new_test_user, tagged

from ..hooks import FIXED, SHIPPED, TEMPLATE, fix_payslip_template
from .common import PayrollFixCase


@tagged("post_install", "-at_install")
class TestPayslipEmail(PayrollFixCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env.ref(TEMPLATE)
        cls.payslip = cls.env["hr.payslip"].create(
            {
                "employee_id": cls.ana.id,
                "contract_id": cls.version.id,
                "struct_id": cls.structure.id,
                "date_from": date(2026, 3, 1),
                "date_to": date(2026, 3, 31),
            }
        )
        cls.payslip.compute_sheet()
        cls.officer = new_test_user(
            cls.env,
            login="nomina_envio",
            name="Oficial Inventado",
            email="oficial.inventado@example.com",
            groups="base.group_user,payroll.group_payroll_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_template_uses_its_recipients(self):
        """2.2: after installation the template uses its own recipients and the
        sender falls back to the user's address."""
        self.assertFalse(self.template.use_default_to)
        self.assertEqual(self.template.email_from, FIXED["email_from"])

    def test_email_reaches_employee(self):
        """2.2: the email for Ana's payslip goes to Ana's work contact."""
        mail = self._send_payslip(self.payslip, self.officer)
        self.assertTrue(mail)
        recipients = mail.recipient_ids.mapped("email") + [mail.email_to or ""]
        self.assertIn("ana.ficticia@example.com", " ".join(recipients))
        self.assertTrue(mail.attachment_ids, "the payslip PDF is attached")

    def test_sender_without_work_email(self):
        """2.2: a sender whose user has no employee with a work email sends from
        the user's own formatted address."""
        mail = self._send_payslip(self.payslip, self.officer)
        self.assertEqual(mail.email_from, self.officer.email_formatted)

    def test_sender_with_work_email(self):
        """2.2: a sender who is an employee with a work email sends from it."""
        self.env["hr.employee"].create(
            {
                "name": "Oficial Inventado",
                "user_id": self.officer.id,
                "work_email": "nomina@example.com",
                "company_id": self.company.id,
            }
        )
        mail = self._send_payslip(self.payslip, self.officer)
        self.assertEqual(mail.email_from, "nomina@example.com")

    def test_customised_template_kept(self):
        """2.2: a template a user has customised is not overwritten: a value the
        user changed stays, and only values still as payroll shipped them are
        fixed."""
        self.template.write(
            {
                "use_default_to": SHIPPED["use_default_to"],
                "email_from": "rh@example.com",
            }
        )
        fix_payslip_template(self.env)
        self.assertEqual(self.template.email_from, "rh@example.com")
        self.assertFalse(self.template.use_default_to)
        self.template.write(
            {"email_from": SHIPPED["email_from"], "email_to": "nominas@example.com"}
        )
        fix_payslip_template(self.env)
        self.assertEqual(self.template.email_to, "nominas@example.com")
        self.assertEqual(self.template.email_from, FIXED["email_from"])
