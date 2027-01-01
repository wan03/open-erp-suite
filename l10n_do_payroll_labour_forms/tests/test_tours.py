# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journey of the labour forms (specs/l10n_do_payroll_filings.md,
acceptance test 51), in Spanish."""

from odoo.tests import HttpCase, tagged

from .common import D, LabourCase


@tagged("post_install", "-at_install")
class TestTours(LabourCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # On a fresh database, the first web client request for Spanish reads
        # the translation files of every installed module; read them here once.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        cls.officer.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})

    def test_51_dgt4_journey(self):
        """Test 51 (R83, R85): the payroll officer creates the DGT-4 of April
        2026, leaves Bruno's exit out and generates the list."""
        elena = self._employee(
            "Elena Nueva Ruiz", 45000.0, "99900000078", start=D(2026, 4, 1)
        )
        elena.version_id.contract_type_id = self.indefinido
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 66000.0})
        self.bruno.version_id.contract_date_end = D(2026, 4, 30)
        self.start_tour(
            "/odoo", "l10n_do_payroll_labour_forms_dgt4_tour", login="nomina_oficial"
        )
        filing = self.Filing.search(
            [("company_id", "=", self.company.id), ("kind", "=", "DGT4")]
        )
        self.assertEqual(
            (filing.period_code, filing.state, filing.generated_by_id),
            ("042026", "generated", self.officer),
        )
        bruno = filing.dgt_line_ids.filtered(
            lambda line: line.employee_id == self.bruno
        )
        self.assertEqual((bruno.excluded, bruno.changed_by_id), (True, self.officer))
        xlsx = filing.output_ids[0]._l10n_do_bytes()
        text = str(self.xlsx_rows(xlsx))
        self.assertIn("Elena Nueva Ruiz", text)
        self.assertNotIn("Bruno", text)
