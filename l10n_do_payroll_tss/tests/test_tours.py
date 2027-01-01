# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journey of specs/l10n_do_payroll_filings.md (acceptance test 48),
in Spanish."""

from odoo.tests import HttpCase, tagged

from .common import B1_SHA256, D, TssCase, example
from .test_am_ar import records


@tagged("post_install", "-at_install")
class TestTours(TssCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # On a fresh database, the first web client request for Spanish reads
        # the translation files of every installed module; read them here once.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})

    def test_48_am_journey(self):
        """Test 48 (R5, R8): the payroll officer creates, checks, generates
        and downloads the AM of March 2026; the payroll manager marks it
        presented. Every label in Spanish."""
        self.march()
        self.answers()
        self.start_tour("/odoo", "l10n_do_payroll_tss_am_tour", login="nomina_oficial")
        filing = self.Filing.search(
            [("company_id", "=", self.company.id), ("kind", "=", "AM")]
        )
        self.assertEqual(len(filing), 1)
        self.assertEqual(
            (filing.period_code, filing.state, filing.generated_by_id),
            ("032026", "generated", self.officer),
        )
        self.assertEqual(filing.file_sha256, B1_SHA256)
        self.assertFalse(self.checks(filing, severity="error"))
        self.assertTrue(
            filing.message_ids.filtered(
                lambda m: "AM_199000013_032026.txt" in str(m.body)
            )
        )
        # What Descargar sends: the stored bytes, under the stored name.
        self.authenticate("nomina_oficial", "nomina_oficial")
        response = self.url_open(
            f"/l10n_do_payroll_tss/download/{filing.output_ids.id}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, example("B1_AM_032026.txt"))
        self.assertIn(
            "AM_199000013_032026.txt", response.headers["Content-Disposition"]
        )

        self.start_tour(
            "/odoo", "l10n_do_payroll_tss_present_tour", login="nomina_admin"
        )
        self.assertEqual(
            (filing.state, filing.presented_reference, filing.presented_by_id),
            ("presented", "SUIR-0001", self.manager),
        )

    def test_nv_journey(self):
        """R35-R40, step F4: the payroll officer computes the NV of April
        2026, leaves Bruno's exit out by hand and generates the file; every
        label in Spanish."""
        elena = self._employee(
            "Elena Nueva Ruiz",
            45000.0,
            "99900000078",
            department=self.ventas,
            start=D(2026, 4, 1),
        )
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 66000.0})
        self.bruno.version_id.contract_date_end = D(2026, 4, 30)
        for employee in (self.ana, self.bruno, self.carla, self.frank, elena):
            self.payslip(employee, 2026, 4).action_payslip_done()
        self.answers()
        self.start_tour("/odoo", "l10n_do_payroll_tss_nv_tour", login="nomina_oficial")
        filing = self.Filing.search(
            [("company_id", "=", self.company.id), ("kind", "=", "NV")]
        )
        self.assertEqual((filing.period_code, filing.state), ("042026", "generated"))
        bruno = filing.line_ids.filtered(lambda line: line.employee_id == self.bruno)
        self.assertEqual((bruno.excluded, bruno.changed_by_id), (True, self.officer))
        content = filing.output_ids._l10n_do_bytes()
        self.assertEqual(len(records(content)), 4)
        self.assertNotIn(b"99900000029", content)
