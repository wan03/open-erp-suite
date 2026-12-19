import io
from datetime import datetime, timedelta
from unittest.mock import patch

from PyPDF2 import PdfFileReader

from odoo.tests import HttpCase, tagged
from odoo.tests.test_cursor import TestCursor

from .common import EcfCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestInvoiceJourney(EcfCommon, HttpCase):
    """Acceptance tests 4, 9 and 15 as a browser journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        now = datetime.utcnow()
        cls.company.l10n_do_ecf_certificate_id = cls._create_certificate(
            not_before=now - timedelta(days=1), not_after=now + timedelta(days=365)
        )
        cls.create_range("31", 1, 100, "2099-12-31")
        cls.env["res.partner"].create(
            {
                "name": "Comprador Tour SRL",
                "vat": "131000002",
                "country_id": cls.env.ref("base.do").id,
                "is_company": True,
            }
        )
        cls.env["product.product"].create(
            {
                "name": "Producto tour",
                "lst_price": 100.0,
                "taxes_id": [(6, 0, cls.tax_18.ids)],
            }
        )

    def setUp(self):
        super().setUp()
        # A real commit runs the post-commit callbacks, where the module sends
        # the e-CF it just posted (issue #11 §3); TestCursor drops them. Run the
        # module's own callbacks after the simulated commit, as a commit would.
        commit = TestCursor.commit

        def commit_and_run_postcommit(cursor):
            callbacks = [
                callback
                for callback in cursor.postcommit._funcs
                if getattr(callback, "l10n_do_ecf_send", False)
            ]
            commit(cursor)
            for callback in callbacks:
                callback()

        self.startPatcher(patch.object(TestCursor, "commit", commit_and_run_postcommit))

    def test_invoice_journey(self):
        """R21, R49-R51, R54, R80-R83: create, confirm, accepted, print."""
        self.start_tour(
            "/odoo/invoicing/new", "l10n_do_ecf_invoice_tour", login=self.env.user.login
        )
        move = self.env["account.move"].search(
            [("partner_id.name", "=", "Comprador Tour SRL")], limit=1
        )
        self.assertEqual(move.name, "E310000000001")
        line = move.invoice_line_ids
        self.assertEqual(line.name, "Servicio de prueba")
        self.assertEqual(line.price_unit, 100)
        self.assertEqual(move.l10n_do_ecf_state, "accepted")
        self.assertEqual(self.fake.count("reception"), 1)

    def test_r80_pdf_renders(self):
        """R80-R83, acceptance 15: the e-CF invoice report renders as a PDF.

        The text of the PDF cannot be extracted in the CI image (wkhtmltopdf embeds
        CID fonts that PyPDF2 1.26 does not decode), so the content is checked on the
        HTML of the same template in test_report.py.
        """
        move = self.make_invoice(date=datetime.utcnow().date())
        pdf, report_type = (
            self.env["ir.actions.report"]
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf("account.account_invoices", move.ids)
        )
        self.assertEqual(report_type, "pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreaterEqual(PdfFileReader(io.BytesIO(pdf)).numPages, 1)
