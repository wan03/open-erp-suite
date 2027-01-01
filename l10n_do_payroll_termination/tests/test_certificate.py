# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81 and the certificate part of acceptance test E16: the "Certificado de
trabajo" says only the entry date, the exit date, the kind of work and the
salary (CT art. 70), never the reason or any settlement amount."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import D, DoTerminationCase

REPORT = "l10n_do_payroll_termination.report_certificado_trabajo"


@tagged("post_install", "-at_install")
class TestCertificate(DoTerminationCase):
    def setUp(self):
        super().setUp()
        self.ana.version_id.job_title = "Ejecutiva de ventas"
        self.record = self.termination(self.ana, D(2026, 9, 30), D(2026, 9, 30))
        self.choose(self.record, "desahucio_empleador")

    def render(self, record, user=None):
        """The certificate as HTML, in Spanish, as the PDF is made from it."""
        Report = self.env["ir.actions.report"].with_context(lang="es_DO")
        html = Report.with_user(user or self.officer)._render_qweb_html(
            REPORT, record.ids
        )[0]
        return html.decode() if isinstance(html, bytes) else html

    def test_e16_certificate(self):
        """E16 (R81, R13): Ana's certificate contains 04/01/2021, 30/09/2026,
        her position and 60,000.00, and not the reason, who chose it, her
        cédula or the notice and severance."""
        self.record.with_user(self.officer).action_confirm()
        html = self.render(self.record)
        for text in (
            "Certificado de trabajo",
            "Prueba Nómina SRL",
            "Ana Ficticia Pérez",
            "04/01/2021",
            "30/09/2026",
            "Ejecutiva de ventas",
            "60,000.00",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)
        for text in (
            "Desahucio",
            "desahucio",
            "Motivo",
            "motivo",
            "Preaviso",
            "preaviso",
            "Cesantía",
            "cesantía",
            "70,499.37",
            "322,282.84",
            "Oficial de nómina",
            "99900000011",
            "Días de preaviso",
        ):
            with self.subTest(absent=text):
                self.assertNotIn(text, html)

    def test_r81_certificate_for_each_reason_is_the_same(self):
        """R81: the certificate reads the same whatever the reason."""
        self.record.with_user(self.officer).action_confirm()
        first = self.render(self.record)
        tomas = self.termination(self.tomas, D(2026, 9, 30))
        self.choose(tomas, "despido")
        tomas.with_user(self.officer).action_confirm()
        self.ana.version_id.job_title = False
        html = self.render(tomas)
        self.assertNotIn("Despido", html)
        self.assertEqual(
            first.count("<tr"), html.count("<tr"), "the same rows for every reason"
        )

    def test_r81_only_after_confirmation(self):
        """R81: the certificate is issued for a confirmed termination, and
        only by payroll users."""
        with self.assertRaises(UserError):
            self.render(self.record)
        report = self.env.ref(REPORT)
        self.assertEqual(report.group_ids, self.env.ref("payroll.group_payroll_user"))
        action = self.record.with_user(self.officer).action_print_certificate()
        self.assertEqual(action["report_name"], report.report_name)
