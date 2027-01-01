# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 38 of specs/payroll_payment_batch.md (R64), and issue #242:
the email template renders on any payslip, also one whose optional fields are
empty."""

from odoo.tests import TransactionCase, tagged

from .common import ANA, PayrollPortalData

SUBJECT = "Nuevo volante de pago disponible"
TEMPLATE = "payroll_portal.mail_template_payslip_published"


@tagged("post_install", "-at_install")
class TestMail(PayrollPortalData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()

    def _mails(self, slip):
        return self.env["mail.mail"].search(
            [("model", "=", "hr.payslip"), ("res_id", "=", slip.id)]
        )

    def test_38_email_on_confirmation(self):
        """Test 38 (R64): with email on, confirming Ana's SLIP/111 sends her
        one email, in Spanish, with the link and no amount or attachment."""
        self.company.payroll_portal_notify = True
        self.s111.compute_sheet()
        self.s111.action_payslip_done()
        mails = self._mails(self.s111)
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails.recipient_ids.mapped("email"), [ANA])
        self.assertEqual(mails.subject, SUBJECT)
        body = " ".join(str(mails.body_html).split())
        self.assertIn(f"/my/payslips/{self.s111.id}", body)
        self.assertIn("Prueba Pagos SRL publicó tu volante de pago del período", body)
        self.assertIn("01/04/2026 – 30/04/2026", body)
        self.assertNotIn("60,000", body)
        self.assertNotIn("60.000", body)
        self.assertFalse(mails.attachment_ids)
        # A later change of the confirmed payslip sends nothing more.
        self.s111.note = "Revisada"
        self.assertEqual(len(self._mails(self.s111)), 1)

    def test_38_email_off(self):
        """Test 38 (R64): with email off (the default), none."""
        self.s111.compute_sheet()
        self.s111.action_payslip_done()
        self.assertFalse(self._mails(self.s111))

    def test_64_email_when_paid(self):
        """R56, R64: with "Al pagarlo", the email goes when the payslip is
        paid, not when it is confirmed; a refund is announced too."""
        self.company.write(
            {"payroll_portal_notify": True, "payroll_portal_publish": "paid"}
        )
        self.s111.compute_sheet()
        self.s111.action_payslip_done()
        self.assertFalse(self._mails(self.s111))
        self.s111.paid = True
        self.assertEqual(len(self._mails(self.s111)), 1)
        self.company.payroll_portal_publish = "confirm"
        # OCA's refund is a copy, which takes the company the user works in.
        self.s101.with_company(self.company).refund_sheet()
        self.assertEqual(len(self._mails(self.s101.refunded_id)), 1)

    def test_64_nobody_to_tell(self):
        """R64: an employee without a user gets no email, and nothing fails."""
        self.company.payroll_portal_notify = True
        nobody = self._employee("Irene Sin Usuario Gil", 30000.0)
        slip = self._payslip(nobody, "SLIP/171", 2026, 3)
        self.assertFalse(self._mails(slip))

    def test_242_template_renders_on_empty_payslip(self):
        """Issue #242: the template renders on a payslip with no number, no
        employee user and a company without email, and Community's install
        check passes."""
        template = self.env.ref(TEMPLATE)
        company = self._company("Prueba Vacía SRL", code="V")
        company.email = False
        employee = self._employee("Sin Datos", 0.0, company=company)
        values = {
            "employee_id": employee.id,
            "company_id": company.id,
            "date_from": "2026-03-01",
            "date_to": "2026-03-31",
        }
        if company.id in self.journals:
            values["journal_id"] = self.journals[company.id].id
        empty = self.env["hr.payslip"].create(values)
        for fname in sorted(template._get_dynamic_field_names()):
            with self.subTest(field=fname):
                rendered = template._render_field(fname, empty.ids, compute_lang=True)[
                    empty.id
                ]
                self.assertNotIn("False", str(rendered))
        template._check_can_be_rendered()
        template.write({"body_html": template.body_html})
        self.assertEqual(template.with_context(lang="es_DO").subject, SUBJECT)
