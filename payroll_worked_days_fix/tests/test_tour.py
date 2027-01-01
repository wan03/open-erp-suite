# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import PayrollFixData


@tagged("post_install", "-at_install")
class TestPayslipTour(PayrollFixData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_payroll_data()
        cls._company_holiday(date(2026, 6, 4))
        cls.officer = new_test_user(
            cls.env,
            login="nomina_recorrido",
            name="Oficial de Recorrido",
            email="oficial.recorrido@example.com",
            groups="base.group_user,payroll.group_payroll_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        # With payroll_account installed, the payslip form shows journals, which
        # need at least read-only accounting rights; that group exists only then.
        readonly = cls.env.ref("account.group_account_readonly", False)
        if readonly:
            cls.officer.group_ids = [Command.link(readonly.id)]

    def test_h1_payslip_with_holiday_and_email(self):
        """H1 (acceptance test 7) and part 2.2, in the browser: a payroll officer
        enters Ana's June 2026 payslip, sees the holiday line, saves, computes, and
        sends it by email from the payslip list; the email goes to Ana."""
        self.start_tour(
            "/odoo", "payroll_worked_days_fix_tour", login="nomina_recorrido"
        )
        payslip = self.env["hr.payslip"].search([("employee_id", "=", self.ana.id)])
        self.assertEqual(len(payslip), 1)
        self.assertEqual(payslip.state, "verify")
        self.assertEqual(
            payslip.worked_days_line_ids.filtered(
                lambda x: x.code == "GLOBAL"
            ).sequence,
            5,
        )
        mail = self.env["mail.mail"].search(
            [("model", "=", "hr.payslip"), ("res_id", "=", payslip.id)]
        )
        self.assertEqual(len(mail), 1)
        recipients = mail.recipient_ids.mapped("email") + [mail.email_to or ""]
        self.assertIn("ana.ficticia@example.com", " ".join(recipients))
        self.assertEqual(mail.email_from, self.officer.email_formatted)
