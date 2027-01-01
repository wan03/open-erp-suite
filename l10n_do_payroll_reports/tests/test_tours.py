# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the payroll reports (specs/l10n_do_payroll_filings.md,
section C), in Spanish."""

from odoo.tests import HttpCase, tagged

from .common import ReportCase


@tagged("post_install", "-at_install")
class TestTours(ReportCase, HttpCase):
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
        cls._officer_manages_ventas()

    def test_reports_journey(self):
        """R73-R76, R80: the payroll officer, who sees Ventas, shows the
        register, the year to date, the employer cost and the headcount of
        March 2026; Bruno (Administración) is in none of them."""
        self.confirm(self.ana, 2026, 3)
        self.confirm(self.carla, 2026, 3)
        self.confirm(self.bruno, 2026, 3)
        self.start_tour("/odoo", "l10n_do_payroll_reports_tour", login="nomina_oficial")
        reports = self.Report.search([("create_uid", "=", self.officer.id)])
        self.assertEqual(
            sorted(reports.mapped("report_type")),
            ["cost", "headcount", "register", "ytd"],
        )
        self.assertTrue(all(reports.mapped("shown")))
        self.assertFalse(any("Bruno" in str(r.html) for r in reports))
