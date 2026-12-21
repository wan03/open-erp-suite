import base64
from datetime import date

from freezegun import freeze_time
from lxml import html as lxml_html

from odoo.tests import tagged

from ..tools.qr import qr_png
from .common import EcfCommon


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-06-15 12:00:00")
class TestPrintedRepresentation(EcfCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ("31", "32", "34", "43"):
            cls.create_range(
                code, 1, 100, None if code in ("32", "34") else "2026-12-31"
            )

    def test_r84_qr_urls(self):
        """R84, acceptance 14: parameter order, encoding and the RFCE variant."""
        Move = self.env["account.move"]
        url = Move._l10n_do_ecf_qr_url_from_values(
            "testecf",
            "199009001",
            "199009002",
            "E310000000001",
            date(2026, 10, 10),
            "1280.00",
            "10-10-2026 09:00:00",
            "a+B/c=",
            False,
        )
        self.assertEqual(
            url,
            "https://ecf.dgii.gov.do/testecf/ConsultaTimbre?RncEmisor=199009001"
            "&RncComprador=199009002&ENCF=E310000000001&FechaEmision=10-10-2026"
            "&MontoTotal=1280.00&FechaFirma=10-10-2026%2009:00:00"
            "&CodigoSeguridad=a%2BB%2Fc%3D",
        )
        url = Move._l10n_do_ecf_qr_url_from_values(
            "ecf",
            "199009001",
            False,
            "E320000000064",
            date(2026, 10, 10),
            "6225.09",
            "10-10-2026 09:00:00",
            "uabnyh",
            True,
        )
        self.assertEqual(
            url,
            "https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=199009001"
            "&ENCF=E320000000064&MontoTotal=6225.09&CodigoSeguridad=uabnyh",
        )
        url = Move._l10n_do_ecf_qr_url_from_values(
            "testecf",
            "199009001",
            "199009002",
            "E430000000001",
            date(2026, 10, 10),
            "10.00",
            "10-10-2026 09:00:00",
            "abcdef",
            False,
        )
        self.assertNotIn("RncComprador", url)

    def _html(self, move):
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "account.account_invoices", move.ids
        )
        return html.decode()

    def test_r80_r83_r86_printed_representation(self):
        """R80-R83, R86, acceptance 15."""
        move = self.make_invoice(
            lines=[
                {"price_unit": 100.0, "quantity": 10, "tax_ids": self.tax_18},
                {"price_unit": 50.0, "quantity": 2, "tax_ids": self.tax_exempt},
            ]
        )
        html = self._html(move)
        for text in (
            "Factura de Crédito Fiscal Electrónica",
            "E310000000001",
            "Fecha Vencimiento",
            "31-12-2026",
            "Código de Seguridad:",
            move.l10n_do_ecf_security_code,
            "Fecha de Firma Digital:",
            "15-06-2026 08:00:00",
            "NOT VALID FOR TAX PURPOSES",
            "(E)",
            "Subtotal gravado",
            "1000.00",
            "Subtotal exento",
            "100.00",
            "Total ITBIS",
            "180.00",
            "1280.00",
        ):
            self.assertIn(text, html)
        images = lxml_html.fromstring(html).xpath("//img[hasclass('l10n_do_ecf_qr')]")
        self.assertEqual(len(images), 1, "R83: the QR image is embedded")
        prefix = "data:image/png;base64,"
        source = images[0].get("src")
        self.assertTrue(source.startswith(prefix))
        document = move.l10n_do_ecf_document_id
        expected_url = move._l10n_do_ecf_qr_url(document)
        self.assertIn(f"CodigoSeguridad={document.security_code[:1]}", expected_url)
        # The image is the QR code of exactly this URL (same encoder settings).
        self.assertEqual(base64.b64decode(source[len(prefix) :]), qr_png(expected_url))
        self.assertNotIn("Contingencia", html)

    def test_r80_type_32_has_no_expiry(self):
        """R80, R84, acceptance 15: no expiry date on a type 32; FC QR URL."""
        move = self.make_invoice(partner=self.partner_b)
        html = self._html(move)
        self.assertIn("Factura de Consumo Electrónica", html)
        self.assertNotIn("Fecha Vencimiento", html)
        values = move._l10n_do_ecf_print_values()
        self.assertTrue(values["qr_url"].startswith("https://fc.dgii.gov.do/testecf/"))

    def test_r80_credit_note_shows_modified_ncf(self):
        """R80: types 33 and 34 show the modified NCF and the code in words."""
        note = self.make_invoice(
            move_type="out_refund",
            l10n_do_ecf_modified_ncf="E310000000099",
            l10n_do_ecf_modified_date="2026-06-01",
            l10n_do_ecf_modification_code="3",
        )
        html = self._html(note)
        self.assertIn("E310000000099", html)
        self.assertIn("Corrige montos del NCF modificado", html)
        self.assertNotIn("Fecha Vencimiento", html)

    def test_r85_contingency_legend(self):
        """R85, R97: documents signed offline carry DGII's legend until final."""
        self.company.l10n_do_ecf_offline = True
        move = self.make_invoice(send=True)
        self.assertIn("modalidad de Contingencia", self._html(move))

    def test_r86_production_has_no_test_mark(self):
        """R86: production documents carry no test mark."""
        self.create_range("31", 1, 100, "2026-12-31", environment="ecf")
        self.env["l10n_do_ecf.environment.wizard"].create(
            {"company_id": self.company.id, "new_environment": "ecf"}
        ).action_confirm()
        move = self.make_invoice()
        self.assertNotIn("NOT VALID FOR TAX PURPOSES", self._html(move))

    def test_r88_email_attachments(self):
        """R88: the send wizard attaches the signed XML with the PDF."""
        move = self.make_invoice()
        attachments = self.env["account.move.send"]._get_invoice_extra_attachments(move)
        self.assertIn(move.l10n_do_ecf_document_id.xml_attachment_id, attachments)
