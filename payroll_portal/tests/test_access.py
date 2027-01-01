# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 32 and the model side of R54, R56, R58, R61-R63 and R65 of
specs/payroll_payment_batch.md."""

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from .common import PayrollPortalData


@tagged("post_install", "-at_install")
class TestAccess(PayrollPortalData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()
        cls.Payslip = cls.env["hr.payslip"]

    def test_32_back_office_unchanged(self):
        """Test 32 (R61): Ana's portal user and Bruno's internal user cannot
        read payslips, their lines or the record of first views."""
        for user in (self.ana_user, self.bruno_user):
            for model in (
                "hr.payslip",
                "hr.payslip.line",
                "payroll.portal.payslip.view",
            ):
                with self.subTest(user=user.login, model=model):
                    with self.assertRaises(AccessError):
                        self.env[model].with_user(user).search_read([], ["id"])
            with self.assertRaises(AccessError):
                self.s101.with_user(user).read(["number"])

    def test_54_scope(self):
        """R54, R62: only confirmed payslips of the employee records linked to
        the user, in any company; not another person's, not a draft, not a
        cancelled one."""
        visible = self.Payslip._payroll_portal_visible(self.ana_user)
        self.assertEqual(visible, self.s101 | self.s091)
        self.assertEqual(self.Payslip._payroll_portal_visible(self.manager), self.s141)
        self.assertEqual(
            self.Payslip._payroll_portal_visible(self.bruno_user), self.s102
        )
        self.assertFalse(self.Payslip._payroll_portal_visible(self.officer))

    def test_54_archived_employee_record(self):
        """R54: the payslips of an archived employee record are found too
        (whether they show is section I's policy)."""
        employees = self.Payslip._payroll_portal_employees(self.ana_user)
        self.assertEqual(employees, self.ana)
        self.ana.action_archive()
        employees = self.Payslip._payroll_portal_employees(self.ana_user)
        self.assertEqual(employees, self.ana)

    def test_56_default_publication(self):
        """R56: payslips are published when confirmed by default."""
        company = self._company("Prueba Tres SRL", code="T")
        self.assertEqual(company.payroll_portal_publish, "confirm")
        self.assertFalse(company.payroll_portal_notify)

    def test_58_report(self):
        """Test 35 (R58): OCA's payslip report by default; a report of another
        model, or one that is not a PDF, is refused."""
        self.assertEqual(
            self.company._payroll_portal_report(),
            self.env.ref("payroll.action_report_payslip"),
        )
        details = self.env.ref("payroll.payslip_details_report")
        self.company.payroll_portal_report_id = details
        self.assertEqual(self.company._payroll_portal_report(), details)
        with self.assertRaises(ValidationError):
            self.company.payroll_portal_report_id = self.env.ref(
                "payroll.action_contribution_register"
            )
        html = details.copy({"report_type": "qweb-html"})
        with self.assertRaises(ValidationError):
            self.company.payroll_portal_report_id = html

    def test_63_first_view_shown_to_payroll_users(self):
        """R63: the first view is stored once and payroll users read it."""
        self.s101._payroll_portal_mark_viewed()
        first = self.s101.with_user(self.manager).payroll_portal_viewed_at
        self.assertTrue(first)
        self.s101._payroll_portal_mark_viewed()
        self.s101.invalidate_recordset()
        self.assertEqual(
            self.s101.with_user(self.manager).payroll_portal_viewed_at, first
        )
        self.assertEqual(
            self.env["payroll.portal.payslip.view"].search_count(
                [("payslip_id", "=", self.s101.id)]
            ),
            1,
        )
        self.assertFalse(self.s091.with_user(self.manager).payroll_portal_viewed_at)

    def test_65_settings_page(self):
        """R65: the payroll manager edits publication, report and email on
        the page "Volantes en el portal"; a payroll officer cannot open it."""
        Settings = self.env["payroll.portal.settings"].with_user(self.manager)
        page = Settings.with_company(self.company).create({})
        self.assertEqual(page.company_id, self.company)
        self.assertEqual(page.publish, "confirm")
        self.assertEqual(page.report_id, self.env.ref("payroll.action_report_payslip"))
        self.assertFalse(page.notify)
        page.write(
            {
                "publish": "paid",
                "report_id": self.env.ref("payroll.payslip_details_report").id,
                "notify": True,
            }
        )
        page.action_save()
        self.assertEqual(self.company.payroll_portal_publish, "paid")
        self.assertEqual(
            self.company.payroll_portal_report_id,
            self.env.ref("payroll.payslip_details_report"),
        )
        self.assertTrue(self.company.payroll_portal_notify)
        with self.assertRaises(AccessError):
            self.env["payroll.portal.settings"].with_user(self.officer).create({})
        menu = self.env.ref("payroll_portal.menu_portal_settings")
        self.assertEqual(
            menu.parent_id, self.env.ref("payroll.payroll_menu_configuration")
        )
        self.assertEqual(menu.group_ids, self.env.ref("payroll.group_payroll_manager"))
