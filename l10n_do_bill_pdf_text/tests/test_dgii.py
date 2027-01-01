"""e-CF printouts and DGII checks (R36-R38, R49, R52) and acceptance test
31."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .test_bill import BillCommon

E31_SIGNED = [
    "Suministros Ficticios SRL",
    "RNC: 1-99-00902-9",
    "FACTURA DE CRÉDITO FISCAL ELECTRÓNICA",
    "e-NCF: E310000000101",
    "Fecha: 10/11/2026",
    "Cliente: Compradora Ficticia SRL",
    "RNC Cliente: 199009012",
    "Subtotal gravado: RD$ 2,500.00",
    "Exento: RD$ 1,000.00",
    "ITBIS 18%: RD$ 450.00",
    "Total a pagar: RD$ 3,950.00",
    "Código de Seguridad: Xy7+pQ",
    "Fecha de Firma Digital: 10-11-2026 09:15:00",
]
E31_URL = (
    "https://ecf.dgii.gov.do/ecf/ConsultaTimbre?RncEmisor=199009029"
    "&RncComprador=199009012&ENCF=E310000000101&FechaEmision=10-11-2026"
    "&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00&CodigoSeguridad=Xy7%2BpQ"
)
P1_NAME = "Representaciones impresas de e-CF sin XML recibido"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDgii(BillCommon):
    def dialog(self, bill, user=None):
        action = self.as_user(bill, user).action_l10n_do_bill_dgii_check()
        return (
            self.as_user(self.env[action["res_model"]], user)
            .with_context(**action["context"])
            .create({})
        )

    def test_36_xml_missing(self):
        """R36: an e-NCF bill without its XML: banner line and info check."""
        reading, bill = self.upload("E31")
        check = self.open_checks(reading)["xml_missing"]
        self.assertEqual(check.severity, "info")
        banner = self.as_user(bill).l10n_do_bill_banner
        self.assertIn("No se ha recibido el XML de este e-CF.", banner)
        self.assertIn(
            "Leída de un documento: verifique los valores antes de contabilizar",
            banner,
        )
        reading, bill = self.upload("B01")
        self.assertNotIn("xml_missing", self.open_checks(reading))

    def test_37_dgii_link(self):
        """R37: the link rebuilt from the values; none without a security
        code; the dialog records the check (R49)."""
        _reading, bill = self.upload_lines(E31_SIGNED)
        dialog = self.dialog(bill)
        self.assertEqual(dialog.url, E31_URL)
        self.assertIn('rel="noopener noreferrer"', dialog.link_html)
        self.assertIn('target="_blank"', dialog.link_html)

        # The same e-NCF again: one bill per document (R56).
        bill.unlink()
        _reading, bill = self.upload("E31-TEXT3960")
        dialog = self.dialog(bill)
        self.assertFalse(dialog.url)
        self.assertIn(
            "No se puede crear el enlace sin el código de seguridad.",
            dialog.link_html,
        )

        _reading, bill = self.upload_lines(
            [
                "Estación Ficticia SRL",
                "RNC: 199009029",
                "e-NCF: E320000000201",
                "Total: 1,180.00",
                "Código de Seguridad: Ab3dE9",
            ]
        )
        self.assertEqual(
            self.dialog(bill).url,
            "https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=199009029"
            "&ENCF=E320000000201&MontoTotal=1180.00&CodigoSeguridad=Ab3dE9",
        )

    def test_49_check_records(self):
        """R49: results, note, user and time; not editable or deletable; the
        latest counts (dgii_check_failed); B series shows the hint and the
        administrator's link."""
        reading, bill = self.upload("B01")
        dialog = self.dialog(bill)
        self.assertFalse(dialog.url)
        self.assertIn(
            "Consulte este NCF en el sitio web de la DGII y luego registre lo que vio.",
            dialog.link_html,
        )
        self.set_param("ncf_check_url", "https://dgii.example/consulta-ncf")
        self.assertIn("https://dgii.example/consulta-ncf", self.dialog(bill).link_html)
        with self.assertRaises(ValidationError):
            self.record_check(bill, "not_valid", note="x" * 501)
        self.record_check(bill, "not_valid", note="Consultado en la página.")
        record = bill.l10n_do_bill_dgii_check_ids[:1]
        self.assertEqual(record.result, "not_valid")
        self.assertEqual(record.user_id, self.luis)
        self.assertTrue(record.checked_at)
        check = self.open_checks(reading)["dgii_check_failed"]
        self.assertEqual(
            check.message, "La última verificación en la DGII registró «No válido»."
        )
        with self.assertRaises(UserError):
            record.with_user(self.marta).write({"result": "valid"})
        with self.assertRaises(UserError):
            record.with_user(self.marta).unlink()
        self.record_check(bill, "valid")
        self.assertNotIn("dgii_check_failed", self.open_checks(reading))
        self.assertEqual(len(bill.l10n_do_bill_dgii_check_ids), 2)

    def test_52_p1(self):
        """R52, R47.3: an e-NCF printout waits for P1; wait_xml refuses;
        manual_check needs a valid DGII check."""
        _reading, bill = self.upload("E31")
        self.confirm(bill)
        self.assertEqual(
            self.post_error(bill),
            f"Elija la configuración «{P1_NAME}» antes de contabilizar.",
        )
        self.set_setting("l10n_do_bill_p1_printout", "wait_xml")
        self.assertEqual(
            self.post_error(bill),
            "La empresa espera el XML del e-CF antes de contabilizar; aún no se ha "
            "recibido.",
        )
        self.set_setting("l10n_do_bill_p1_printout", "manual_check")
        self.assertIn("Registre una verificación válida", self.post_error(bill))
        self.record_check(bill, "valid")
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")

    def test_31_ask_for_the_xml(self):
        """Test 31."""
        _reading, bill = self.upload("E31")
        mails_before = self.env["mail.mail"].search_count([])
        action = self.as_user(bill).action_l10n_do_bill_request_xml()
        self.assertEqual(action["res_model"], "mail.compose.message")
        composer = (
            self.as_user(self.env["mail.compose.message"])
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(composer.partner_ids, self.supplier)
        self.assertEqual(self.supplier.email, "ventas@suministros.example")
        self.assertEqual(composer.subject, "XML del e-CF E310000000101")
        for text in ("E310000000101", "10/11/2026", "3,950.00"):
            self.assertIn(text, composer.body)
        self.assertFalse(composer.attachment_ids)
        self.assertEqual(self.env["mail.mail"].search_count([]), mails_before)
        _reading, bill = self.upload("B01")
        with self.assertRaises(UserError):
            self.as_user(bill).action_l10n_do_bill_request_xml()
