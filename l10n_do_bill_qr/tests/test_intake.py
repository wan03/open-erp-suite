# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The QR code in the intake: acceptance tests 19 to 23 of
specs/l10n_do_bill_pdf_text.md (R6.4, R31-R35), R2.2 and R65."""

import importlib.util
import io
import tempfile

from PIL import Image

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_do_bill_pdf_text.tests.test_bill import BillCommon
from odoo.addons.l10n_do_bill_pdf_text.tests.test_dgii import E31_URL

from ..tools import qr
from .fixtures import make_fixtures

HAS_PDFIUM = importlib.util.find_spec("pypdfium2") is not None
E31_QR_VALUES = {
    "supplier_rnc": "199009029",
    "buyer_rnc": "199009012",
    "fiscal_number": "E310000000101",
    "invoice_date": "2026-11-10",
    "total": "3950.00",
    "security_code": "Xy7+pQ",
    "signature_time": "10-11-2026 09:15:00",
}


class QrCommon(BillCommon):
    """The common data of the acceptance tests with switch 2 on, and the QR
    fixtures of Appendix B."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.l10n_do_bill_qr_enabled = True
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_bill_qr"], ["es_DO"], overwrite=True
        )
        directory = tempfile.TemporaryDirectory(prefix="l10n_do_bill_qr_intake_")
        cls.addClassCleanup(directory.cleanup)
        cls.qr_files = {
            name: path.read_bytes()
            for name, path in make_fixtures.make_all(directory.name).items()
        }

    def upload_qr(self, name, data=None):
        """Luis uploads a QR fixture; (reading, bill)."""
        _action, readings = self.upload_files([(name, data or self.qr_files[name])])
        self.assertEqual(len(readings), 1)
        return readings, readings.bill_id

    def sources(self, reading, source):
        return {
            key: value
            for key, (value, value_source, confidence) in self.current(reading).items()
            if value_source == source and confidence == "high"
        }


@tagged("post_install_l10n", "post_install", "-at_install")
class TestQrIntake(QrCommon):
    def test_19_qr_in_a_pdf(self):
        """Test 19 (R31.1, R32, R33, R37): the QR values, high; amounts by
        rate from the text; xml_missing; the DGII link rebuilt from them."""
        reading, bill = self.upload_qr("e31-qr.pdf")
        self.assertEqual(reading.state, "to_review")
        self.assertEqual(reading.kind, "pdf")
        self.assertEqual(self.sources(reading, "qr"), E31_QR_VALUES)
        self.assertEqual(
            self.values(reading)["total"].detail, "Código QR en la página 1"
        )
        current = self.current(reading)
        self.assertEqual(current["taxable_18"][:2], ("2500.00", "text"))
        self.assertEqual(current["itbis_18"][:2], ("450.00", "text"))
        self.assertEqual(current["exempt"][:2], ("1000.00", "text"))
        self.assertEqual(self.open_checks(reading)["xml_missing"].severity, "info")
        self.assertNotIn("qr_text_mismatch", self.open_checks(reading))
        self.assertIn(
            "No se ha recibido el XML de este e-CF.",
            self.as_user(bill).l10n_do_bill_banner,
        )
        action = self.as_user(bill).action_l10n_do_bill_dgii_check()
        dialog = (
            self.as_user(self.env[action["res_model"]])
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(dialog.url, E31_URL)

    def test_20_qr_drawn_as_vectors(self):
        """Test 20 (R31.3): with pypdfium2 the same values as test 19; without
        it (this distribution does not install it, Q2), no QR values, info
        qr_drawn_not_searched, values from the text only."""
        reading, _bill = self.upload_qr("e31-vector.pdf")
        if HAS_PDFIUM:
            self.assertEqual(self.sources(reading, "qr"), E31_QR_VALUES)
            self.assertNotIn("qr_drawn_not_searched", self.info_codes(reading))
            return
        self.assertEqual(self.sources(reading, "qr"), {})
        self.assertIn("qr_drawn_not_searched", self.info_codes(reading))
        self.assertEqual(self.current(reading)["total"][:2], ("3950.00", "text"))
        self.assertEqual(
            self.current(reading)["supplier_rnc"][:2], ("199009029", "text")
        )

    def test_20_searched_only_with_switch_2(self):
        """R2.2, R31: with switch 2 off, a PDF's QR code is not searched."""
        self.company.l10n_do_bill_qr_enabled = False
        reading, _bill = self.upload_qr("e31-qr.pdf")
        self.assertEqual(self.sources(reading, "qr"), {})
        self.assertNotIn("qr_drawn_not_searched", self.info_codes(reading))
        self.assertEqual(self.current(reading)["total"][:2], ("3950.00", "text"))

    def test_21_qr_against_text(self):
        """Test 21 (R34): the QR total wins, the printed one is an
        alternative; qr_text_mismatch until Luis confirms the total."""
        reading, _bill = self.upload_qr("e31-qr-3960.pdf")
        total = self.values(reading)["total"]
        self.assertEqual((total.value, total.source), ("3950.00", "qr"))
        self.assertIn(
            ("3960.00", "text"),
            [(item["value"], item["source"]) for item in total.alternatives],
        )
        check = self.open_checks(reading)["qr_text_mismatch"]
        self.assertEqual(check.severity, "error")
        self.assertEqual(
            check.message,
            "El código QR y el texto impreso no coinciden: Total (QR 3,950.00; "
            "texto 3,960.00)",
        )
        self.as_user(total).action_confirm()
        self.assertNotIn("qr_text_mismatch", self.open_checks(reading))

    def test_22_untrusted_qr(self):
        """Test 22 (R32, R33.2, R68): a code that is not DGII's is listed
        escaped and never used."""
        reading, bill = self.upload_qr("qr-evil.pdf")
        check = self.open_checks(reading)["qr_not_dgii"]
        self.assertEqual(check.severity, "warning")
        self.assertEqual(
            check.message,
            "Se encontró un código QR, pero no es un código de verificación de la "
            "DGII; se ignoró.",
        )
        self.assertEqual(reading.qr_ignored, qr.shown_text(make_fixtures.QR_EVIL_URL))
        self.assertEqual(self.sources(reading, "qr"), {})
        self.assertEqual(self.current(reading)["total"][:2], ("3950.00", "text"))
        action = self.as_user(bill).action_l10n_do_bill_dgii_check()
        dialog = (
            self.as_user(self.env[action["res_model"]])
            .with_context(**action["context"])
            .create({})
        )
        self.assertFalse(dialog.url)
        self.assertNotIn("evil", dialog.link_html or "")

    def test_22_test_environment(self):
        """Test 22 (R33.3): a code of DGII's test environment → refused, no
        bill."""
        before = self.env["account.move"].search_count([])
        reading, bill = self.upload_qr("e31-testenv.pdf")
        self.assertEqual(reading.state, "refused")
        self.assertEqual(reading.reason_code, "qr_test_environment")
        self.assertFalse(bill)
        self.assertIn("(testecf)", self.as_user(reading).reason_message)
        self.assertEqual(
            self.as_user(reading).reason_message,
            "El código QR pertenece a un ambiente de pruebas de la DGII (testecf); "
            "no es un comprobante fiscal.",
        )
        self.assertEqual(self.env["account.move"].search_count([]), before)

    def test_33_1_several_qr(self):
        """R33.1: recognised codes with different e-NCF → several_qr, closed
        when a person confirms the fiscal number."""
        other = make_fixtures.E31_QR_URL.replace("E310000000101", "E310000000102")
        data = make_fixtures.text_pdf(
            [
                (make_fixtures.E31_LINES, make_fixtures.E31_QR_URL, None, 300),
                (["Copia"], other, None, 300),
            ]
        )
        reading, _bill = self.upload_qr("dos-qr.pdf", data)
        check = self.open_checks(reading)["several_qr"]
        self.assertEqual(check.severity, "error")
        self.assertEqual(
            check.message,
            "El archivo tiene códigos QR de distintos e-NCF: E310000000101, "
            "E310000000102.",
        )
        self.assertEqual(self.current(reading)["fiscal_number"][0], "E310000000101")
        self.as_user(self.values(reading)["fiscal_number"]).action_confirm()
        self.assertNotIn("several_qr", self.open_checks(reading))

    def test_23_photo_of_a_consumer_ecf(self):
        """Test 23 (R35, R31.2, R27): a photo; values from its QR code; the
        person completes the amounts and the date."""
        reading, bill = self.upload_qr("photo-e32.png")
        self.assertEqual(reading.kind, "image")
        self.assertEqual(
            self.sources(reading, "qr"),
            {
                "supplier_rnc": "199009029",
                "fiscal_number": "E320000000201",
                "total": "1180.00",
                "security_code": "Ab3dE9",
            },
        )
        self.assertEqual(self.values(reading)["total"].detail, "Código QR en la foto")
        checks = self.open_checks(reading)
        self.assertIn("date_missing", checks)
        self.assertEqual(checks["tax_breakdown_missing"].severity, "error")
        self.assertIn("setting_needed", checks)
        self.assertEqual(
            self.lines(bill),
            [
                (
                    "Total del documento – E320000000201",
                    1180.0,
                    self.env["account.tax"],
                )
            ],
        )
        self.assertEqual(
            bill.message_main_attachment_id.raw, self.qr_files["photo-e32.png"]
        )
        self.assertEqual(bill.message_main_attachment_id.mimetype, "image/png")

        values = self.values(reading)
        self.as_user(values["taxable_18"]).write({"edit_value": "1,000.00"})
        self.as_user(values["itbis_18"]).write({"edit_value": "180.00"})
        self.as_user(values["invoice_date"]).write({"edit_value": "12/11/2026"})
        self.set_s1("credit")
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.tax_18_purch)
        self.assertEqual(bill.amount_total, 1180.0)
        checks = self.open_checks(reading)
        for code in ("date_missing", "tax_breakdown_missing", "setting_needed"):
            self.assertNotIn(code, checks)

    def test_23_huge_photo(self):
        """Test 23, R15: a 50-megapixel PNG fails too_large before its pixels
        are decoded.

        Community downsizes uploaded PNG and JPEG images larger than
        base.image_autoresize_max_px when it stores them, before this module
        sees them; the test turns that off, as a business may (see the PR's
        questions)."""
        self.env["ir.config_parameter"].set_param("base.image_autoresize_max_px", "0")
        reading, _bill = self.upload_qr("huge.png")
        self.assertEqual(reading.kind, "image")
        self.assertEqual(reading.state, "failed")
        self.assertEqual(reading.reason_code, "too_large")
        self.assertEqual(
            self.as_user(reading).reason_message,
            "El archivo supera 40 MP y no se leyó.",
        )

    def test_35_photo_without_qr(self):
        """R35: a photo without a recognised QR code is nothing_read,
        no_text."""
        buffer = io.BytesIO()
        Image.new("L", (400, 300), 230).save(buffer, "PNG")
        reading, bill = self.upload_qr("foto.png", buffer.getvalue())
        self.assertEqual(reading.kind, "image")
        self.assertEqual(reading.state, "nothing_read")
        self.assertIn("no_text", self.info_codes(reading))
        self.assertTrue(bill)

    def test_r7_3_photo_in_the_chatter(self):
        """R7.3, R12.4: a photo posted on an empty draft vendor bill is read
        into it, through the image file type."""
        empty = (
            self.env["account.move"]
            .with_user(self.luis)
            .create({"move_type": "in_invoice", "journal_id": self.bills_journal.id})
        )
        attachment = (
            self.env["ir.attachment"]
            .with_user(self.luis)
            .create(
                {
                    "name": "foto.png",
                    "raw": self.qr_files["photo-e32.png"],
                    "res_model": "account.move",
                    "res_id": empty.id,
                }
            )
        )
        empty.with_user(self.luis).message_post(
            body="Factura", attachment_ids=attachment.ids, message_type="comment"
        )
        reading = self.Reading.sudo().search([("bill_id", "=", empty.id)])
        self.assertEqual(reading.channel, "chatter")
        self.assertEqual(reading.kind, "image")
        self.assertEqual(
            self.current(reading)["fiscal_number"][:2], ("E320000000201", "qr")
        )

    def test_r6_4_images_only_with_switch_2(self):
        """R6.4: with switch 2 off, a photo is left to Community's import."""
        self.company.l10n_do_bill_qr_enabled = False
        _action, readings = self.upload_files(
            [("photo-e32.png", self.qr_files["photo-e32.png"])]
        )
        self.assertFalse(readings)

    def test_r2_2_switch_needs_switch_1(self):
        """R2.2: switch 2 needs switch 1 (qr_needs_pdf); switching 1 off
        switches 2 off."""
        self.company.l10n_do_bill_enabled = False
        self.assertFalse(self.company.l10n_do_bill_qr_enabled)
        with self.assertRaises(ValidationError) as caught:
            self.company.with_context(lang="es_DO").l10n_do_bill_qr_enabled = True
        self.assertEqual(
            caught.exception.args[0],
            "Active primero la lectura de facturas de proveedores desde PDF.",
        )
        self.company.with_user(self.marta)._l10n_do_bill_set(
            {"l10n_do_bill_enabled": True, "l10n_do_bill_qr_enabled": True}
        )
        self.assertTrue(self.company.l10n_do_bill_qr_enabled)

    def test_r2_2_settings_form(self):
        """R2.2: the settings form shows and saves switch 2."""
        settings = self.env["l10n_do_bill.settings"].with_user(self.marta).create({})
        self.assertTrue(settings.qr_enabled)
        settings.qr_enabled = False
        settings.action_save()
        self.assertFalse(self.company.l10n_do_bill_qr_enabled)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestQrAndXml(QrCommon):
    """R65: the QR code's security code against the received XML's."""

    def test_65_security_code_of_the_qr(self):
        result = self.receive(self.f31())
        self.assertEqual(result["status"], 200, result.get("internal_reason"))
        self.run_cron()
        record = self.received_record("E310000000101")[:1]
        reading, _none = self.upload_qr("e31-qr.pdf")
        self.assertEqual(reading.state, "attached")
        self.assertEqual(self.values(reading)["security_code"].source, "qr")
        check = self.open_checks(reading)["security_code_differs"]
        self.assertEqual(
            check.message,
            f"El código de seguridad del PDF (Xy7+pQ) difiere del del XML "
            f"({record.security_code}).",
        )
