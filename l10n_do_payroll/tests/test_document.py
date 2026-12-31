# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section M of specs/l10n_do_payroll.md: the payslip document "Volante de
pago" (R95-R97), with acceptance test 42, and the payslip email (R94)."""

from lxml import etree

from odoo.tests import tagged

from .common import D
from .test_fortnightly import DoFortnightCase
from .test_monthly import DoMonthlyCase

REPORT = "l10n_do_payroll.report_volante_pago"


class DoDocumentMixin:
    def render(self, slips, lang="es_DO"):
        """The document as HTML, in ``lang``; tests render the HTML Odoo turns
        into the PDF."""
        html = (
            self.env["ir.actions.report"]
            .with_context(lang=lang)
            ._render_qweb_html(REPORT, slips.ids)[0]
        )
        return html.decode() if isinstance(html, bytes) else html


@tagged("post_install", "-at_install")
class TestDocument(DoDocumentMixin, DoMonthlyCase):
    """Acceptance test 42 (R95, R105), R96 and R97."""

    def test_42_volante_de_pago(self):
        """Test 42 (R95, R105): Ana's March 2026 document, in Spanish, shows
        her identity, department, earnings, deductions and net pay, and not the
        employer contributions."""
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        html = self.render(slip)
        for text in (
            "Volante de pago",
            "Prueba Nómina SRL",
            "199000013",
            "Ana Ficticia Pérez",
            "99900000011",
            "199000021",
            "Ventas",
            "01/01/2025",
            "01/03/2026",
            "31/03/2026",
            slip.number,
            "Salario",
            "60,000.00",
            "1,824.00",
            "1,722.00",
            "3,486.65",
            "52,967.35",
            "Neto a pagar",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)
        for text in ("4,254.00", "4,260.00", "9,774.00", "Costo patronal", "D-C"):
            with self.subTest(absent=text):
                self.assertNotIn(text, html)

    def test_r95_credits_and_other_deductions(self):
        """R95: ISR before credits, each credit applied, ISR withheld and the
        other deductions, each on its own line."""
        self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": self.ana.id,
                "credit_type": "saldo_favor_ir13",
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "PRUEBA-1",
            }
        )
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_DESC": 250.0})
        html = self.render(slip)
        for text in (
            "ISR antes de créditos",
            "Saldo a favor (IR-13)",
            "ISR retenido",
            "Otros descuentos",
            "250.00",
            "56,204.00",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_r96_refund_and_correction(self):
        """R96: a refund prints as "Reverso del volante <number>" with the
        opposite amounts; R95: the corrected payslip names the one it
        corrects."""
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        self.env["l10n_do.payroll.payslip.reverse"].with_context(
            active_model="hr.payslip", active_id=slip.id
        ).create({"reason": "Salario incorrecto"}).action_reverse()
        html = self.render(slip.refunded_id)
        self.assertIn(f"Reverso del volante {slip.number}", html)
        self.assertIn("-52,967.35", html)
        self.assertIn("-60,000.00", html)
        action = slip.action_l10n_do_create_correction()
        corrected = self.env["hr.payslip"].browse(action["res_id"])
        corrected.compute_sheet()
        html = self.render(corrected)
        self.assertIn(f"Corrige el volante {slip.number}", html)
        self.assertNotIn("Reverso", html)

    def test_r97_stable_report_and_blocks(self):
        """R97: the report's id is stable and its template has the named blocks
        later modules extend."""
        report = self.env.ref(REPORT)
        self.assertEqual(report.model, "hr.payslip")
        self.assertEqual(
            report.report_name, "l10n_do_payroll.report_volante_pago_template"
        )
        view = self.env.ref("l10n_do_payroll.report_volante_pago_document")
        arch = etree.fromstring(view.arch_db)
        for name in ("header", "earnings", "deductions", "footer"):
            with self.subTest(block=name):
                self.assertEqual(len(arch.xpath(f"//*[@name='{name}']")), 1)
        self.assertEqual(
            report.with_context(lang="es_DO").name, "Volante de pago"
        )

    def test_mail_template_renders_with_empty_fields(self):
        """Odoo renders each mail template on an existing record when the
        module is installed or updated (#242): the payslip email renders on a
        payslip whose optional fields are empty, and in Spanish on a full
        one."""
        template = self.env.ref("l10n_do_payroll.mail_template_volante_pago")
        nobody = self.env["hr.employee"].create(
            {"name": "Empleado Sin Datos", "company_id": self.company.id}
        )
        empty = self.env["hr.payslip"].create(
            {
                "employee_id": nobody.id,
                "company_id": self.company.id,
                "date_from": D(2026, 3, 1),
                "date_to": D(2026, 3, 31),
                "journal_id": self.journal.id,
            }
        )
        self.assertFalse(empty.number)
        for field in ("subject", "body_html", "partner_to", "email_from", "lang"):
            with self.subTest(field=field):
                template._render_field(field, empty.ids)
        slip = self.payslip(self.ana, 2026, 3)
        subject = template.with_context(lang="es_DO")._render_field(
            "subject", slip.ids
        )[slip.id]
        self.assertIn("Volante de pago", subject)
        self.assertIn(slip.number, subject)
        body = template.with_context(lang="es_DO")._render_field(
            "body_html", slip.ids
        )[slip.id]
        self.assertIn("Ana Ficticia Pérez", body)
        self.assertNotIn("52,967.35", body, "amounts stay in the document")

    def test_r94_officer_sends_the_document(self):
        """R94: the payroll officer sends the payslip by email, with the
        document attached."""
        self._officer_manages_ventas()
        self.ana.work_email = "ana.ficticia@example.com"
        self.ana.work_contact_id.lang = "es_DO"
        slip = self.payslip(self.ana, 2026, 3)
        action = slip.with_user(self.officer).action_l10n_do_send()
        composer = (
            self.env[action["res_model"]]
            .with_user(self.officer)
            .with_context(**action["context"])
            .create({})
        )
        self.assertIn("Volante de pago", composer.subject)
        composer._action_send_mail()
        message = slip.message_ids[0]
        self.assertIn(self.ana.work_contact_id, message.partner_ids)
        self.assertEqual(len(message.attachment_ids), 1)


@tagged("post_install", "-at_install")
class TestFortnightDocument(DoDocumentMixin, DoFortnightCase):
    """R95: a fortnight's document says which fortnight it is."""

    def test_r95_fortnights(self):
        self.use("D10", "proporcional")
        self.ana.create_version(
            {
                "date_version": D(2026, 1, 1),
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )
        first = self.fortnight(self.ana, 2026, 3, 1)
        self.assertIn("Primera quincena", self.render(first))
        first.action_payslip_done()
        second = self.fortnight(self.ana, 2026, 3, 2)
        html = self.render(second)
        self.assertIn("Segunda quincena", html)
        self.assertNotIn("Primera quincena", html)
