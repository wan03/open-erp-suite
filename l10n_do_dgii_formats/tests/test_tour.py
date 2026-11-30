from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTour(DgiiCommon, HttpCase):
    """Acceptance test 21 as a browser journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(
            cls.env,
            login="contable_tour",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_at21_accountant_checks_and_downloads(self):
        """AT-21 (R45-R47, R79): create, generate, read the rows, filter errors,
        download; then an error row leads to its bill."""
        self.bill(
            self.suplidor,
            "B0100000123",
            "2026-03-10",
            [
                (self.consulting, 10000.0, self.taxes("tax_18_purch_serv")),
                (self.paper, 5000.0, self.taxes("tax_18_purch")),
            ],
        )
        self.start_tour("/odoo", "l10n_do_dgii_formats_606_tour", login="contable_tour")
        report = self.env["l10n_do_dgii.report"].search(
            [("format", "=", "606"), ("period", "=", "202603")]
        )
        self.assertEqual(report.state, "generated")
        self.assertEqual(report.create_uid, self.accountant)
        # R79: the download returns the stored file, with DGII's file name.
        self.authenticate("contable_tour", "contable_tour")
        response = self.url_open(report.action_download()["url"])
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "DGII_F_606_131000001_202603.TXT",
            response.headers.get("Content-Disposition", ""),
        )
        self.assertEqual(response.content, report.attachment_id.raw)
        self.assert_dgii_file(report, "at21")

        nobody = self.env["res.partner"].create({"name": "Suplidor Sin RNC"})
        report.invalidate_recordset()
        self.bill(nobody, "B0100000999", "2026-03-12", [(self.paper, 100.0, False)])
        self.start_tour(
            "/odoo/action-l10n_do_dgii_formats.action_report",
            "l10n_do_dgii_formats_606_errors_tour",
            login="contable_tour",
        )
        report.invalidate_recordset()
        self.assertTrue(report.error_count)
        self.assertFalse(report.attachment_id)
