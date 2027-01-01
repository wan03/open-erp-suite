# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journey of specs/l10n_do_payroll_filings.md (acceptance test 49),
in Spanish."""

from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import ProfitSharingCase


@tagged("post_install", "-at_install")
class TestTours(ProfitSharingCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._gabriela()
        cls.company.l10n_do_payroll_journal_id = cls.journal
        # On a fresh database, the first web client request for Spanish reads
        # the translation files of every installed module; read them here once.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        cls.manager.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})

    def test_49_profit_sharing_journey(self):
        """Test 49 (R63-R66): the payroll manager creates the 2026 run, types
        the profit and its source, computes, confirms and creates the
        payments. Every label in Spanish."""
        self.answers(DP1="salario_vigente")
        self.start_tour(
            "/odoo", "l10n_do_payroll_profit_sharing_tour", login="nomina_admin"
        )
        run = self.Run.search([("company_id", "=", self.company.id)])
        self.assertEqual(len(run), 1)
        self.assertEqual(
            (
                run.date_from,
                run.date_to,
                run.payment_date,
                run.profit,
                run.profit_source,
                run.amount_to_share,
                run.state,
                run.confirmed_by_id,
            ),
            (
                D(2026, 1, 1),
                D(2026, 12, 31),
                D(2027, 4, 15),
                5000000.0,
                "IR-2 2026",
                500000.0,
                "confirmed",
                self.manager,
            ),
        )
        self.assertEqual(
            [round(share, 2) for share in run.line_ids.mapped("share")],
            [113302.56, 75535.04],
        )
        self.assertEqual(run.payslip_ids.employee_id, self.ana | self.gabriela)
        self.assertEqual(set(run.payslip_ids.mapped("date_from")), {D(2027, 4, 1)})
        self.assertTrue(run.report_attachment_id)
