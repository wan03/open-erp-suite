# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The DGII QR parser (specs/l10n_do_bill_pdf_text.md R32, R33 values, R68;
acceptance test 22, parser part)."""

from datetime import date, datetime
from decimal import Decimal

from odoo.tests import tagged

from ..tools import qr
from .common import NoNetworkCase
from .fixtures.make_fixtures import (
    E31_QR_URL,
    E31_TESTENV_URL,
    PHOTO_E32_URL,
    QR_EVIL_URL,
)

FULL_QUERY = (
    "RncEmisor=199009029&RncComprador=199009012&ENCF=E310000000101"
    "&FechaEmision=10-11-2026&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00"
    "&CodigoSeguridad=Xy7%2BpQ"
)
FULL_PATH = "https://ecf.dgii.gov.do/ecf/ConsultaTimbre?"


@tagged("post_install", "-at_install")
class TestQrParser(NoNetworkCase):
    def assertNotRecognised(self, text, reason=None):
        result, why = qr.recognise(text)
        self.assertIsNone(result, f"{text!r} should not be recognised")
        self.assertIsNone(qr.parse_dgii_qr(text))
        self.assertTrue(why)
        if reason:
            self.assertEqual(why, reason, text)

    def test_r32_full_form(self):
        """R32, R33, test 19: E31-QR's URL gives the seven values, high."""
        result = qr.parse_dgii_qr(E31_QR_URL)
        self.assertEqual(result.form, "full")
        self.assertEqual(result.environment, "ecf")
        self.assertFalse(result.is_test_environment)
        self.assertEqual(result.host, "ecf.dgii.gov.do")
        self.assertEqual(result.supplier_rnc, "199009029")
        self.assertEqual(result.buyer_rnc, "199009012")
        self.assertEqual(result.fiscal_number, "E310000000101")
        self.assertEqual(result.invoice_date, date(2026, 11, 10))
        self.assertEqual(result.total, Decimal("3950.00"))
        self.assertEqual(result.signature_time, datetime(2026, 11, 10, 9, 15, 0))
        # R32: values percent-decoded once; %2B is the "+" of the code.
        self.assertEqual(result.security_code, "Xy7+pQ")

    def test_r32_short_form(self):
        """R32, R33.4, test 23: the short form of a type-32 gives no date, no buyer
        and no signature time."""
        result = qr.parse_dgii_qr(PHOTO_E32_URL)
        self.assertEqual(result.form, "short")
        self.assertEqual(result.host, "fc.dgii.gov.do")
        self.assertEqual(result.supplier_rnc, "199009029")
        self.assertEqual(result.fiscal_number, "E320000000201")
        self.assertEqual(result.total, Decimal("1180.00"))
        self.assertEqual(result.security_code, "Ab3dE9")
        self.assertIsNone(result.buyer_rnc)
        self.assertIsNone(result.invoice_date)
        self.assertIsNone(result.signature_time)

    def test_r32_full_form_without_buyer(self):
        """R32: RncComprador only when the document has a buyer."""
        text = E31_QR_URL.replace("&RncComprador=199009012", "")
        result = qr.parse_dgii_qr(text)
        self.assertEqual(result.form, "full")
        self.assertIsNone(result.buyer_rnc)
        self.assertEqual(result.fiscal_number, "E310000000101")

    def test_r32_cedula_and_amount_forms(self):
        """R32: an RNC of 11 digits (cédula); an amount with 0 or 1 decimals."""
        text = E31_QR_URL.replace("RncEmisor=199009029", "RncEmisor=99900000001")
        text = text.replace("MontoTotal=3950.00", "MontoTotal=3950")
        result = qr.parse_dgii_qr(text)
        self.assertEqual(result.supplier_rnc, "99900000001")
        self.assertEqual(result.total, Decimal("3950"))
        text = E31_QR_URL.replace("MontoTotal=3950.00", "MontoTotal=3950.5")
        self.assertEqual(qr.parse_dgii_qr(text).total, Decimal("3950.5"))

    def test_22_case_ignored(self):
        """Test 22: path and parameter names are compared ignoring case."""
        text = (
            "https://ecf.dgii.gov.do/ECF/consultatimbre?rncemisor=199009029"
            "&rnccomprador=199009012&encf=E310000000101&fechaemision=10-11-2026"
            "&montototal=3950.00&fechafirma=10-11-2026%2009:15:00"
            "&codigoseguridad=Xy7%2BpQ"
        )
        result = qr.parse_dgii_qr(text)
        self.assertEqual(result.supplier_rnc, "199009029")
        self.assertEqual(result.environment, "ecf")
        self.assertEqual(result.security_code, "Xy7+pQ")
        # Parameters in another order are the same parameters.
        shuffled = FULL_PATH + "&".join(reversed(FULL_QUERY.split("&")))
        self.assertEqual(qr.parse_dgii_qr(shuffled), qr.parse_dgii_qr(E31_QR_URL))

    def test_22_test_environments(self):
        """R32, R33.3, test 22 (E31-TESTENV): certecf and testecf are recognised and
        say so; the refusal itself is the intake's (step I6)."""
        result = qr.parse_dgii_qr(E31_TESTENV_URL)
        self.assertEqual(result.environment, "testecf")
        self.assertTrue(result.is_test_environment)
        result = qr.parse_dgii_qr(E31_QR_URL.replace("/ecf/", "/certecf/"))
        self.assertEqual(result.environment, "certecf")
        self.assertTrue(result.is_test_environment)
        self.assertNotRecognised(E31_QR_URL.replace("/ecf/", "/prodecf/"), "path")

    def test_22_not_dgii(self):
        """Test 22: QR-EVIL, plain http, javascript and a 5-character code are not
        recognised."""
        self.assertNotRecognised(QR_EVIL_URL, "host")
        self.assertNotRecognised(
            "https://ecf.dgii.gov.do.evil.example/ecf/ConsultaTimbre?" + FULL_QUERY,
            "host",
        )
        self.assertNotRecognised(
            "http://ecf.dgii.gov.do/ecf/ConsultaTimbre?" + FULL_QUERY
        )
        self.assertNotRecognised("javascript:alert(1)")
        self.assertNotRecognised(
            E31_QR_URL.replace("CodigoSeguridad=Xy7%2BpQ", "CodigoSeguridad=Xy7+p"),
            "CodigoSeguridad",
        )

    def test_r32_host_exactly(self):
        """R32: the host exactly, lower case, with no user and no port."""
        for netloc in (
            "ECF.dgii.gov.do",
            "ecf.dgii.gov.do.",
            "ecf.dgii.gov.do:443",
            "user@ecf.dgii.gov.do",
            "user:pw@ecf.dgii.gov.do",
            "dgii.gov.do",
            "www.ecf.dgii.gov.do",
            "ecf.dgii.gov.do@evil.example",
            "evil.example#@ecf.dgii.gov.do",
        ):
            self.assertNotRecognised(E31_QR_URL.replace("ecf.dgii.gov.do", netloc, 1))

    def test_r32_path(self):
        """R32: /<env>/ConsultaTimbre or /<env>/ConsultaTimbreFC, nothing else."""
        for path in (
            "/ecf/ConsultaTimbre/",
            "/ecf//ConsultaTimbre",
            "/ecf/ConsultaTimbreX",
            "/ConsultaTimbre",
            "/x/ecf/ConsultaTimbre",
            "/ecf/ConsultaTimbre;x=1",
            "/ecf/Consulta%54imbre",
        ):
            self.assertNotRecognised(
                E31_QR_URL.replace("/ecf/ConsultaTimbre", path), "path"
            )
        # The short path with the full parameters, or the reverse, is refused.
        self.assertNotRecognised(
            E31_QR_URL.replace("ConsultaTimbre", "ConsultaTimbreFC"), "parameters"
        )
        self.assertNotRecognised(
            PHOTO_E32_URL.replace("ConsultaTimbreFC", "ConsultaTimbre"), "parameters"
        )

    def test_r32_parameters(self):
        """R32: exactly the listed parameters, once each."""
        self.assertNotRecognised(
            E31_QR_URL.replace("&MontoTotal=3950.00", ""), "parameters"
        )
        self.assertNotRecognised(E31_QR_URL + "&Extra=1", "parameters")
        self.assertNotRecognised(E31_QR_URL + "&MontoTotal=3950.00", "parameters")
        self.assertNotRecognised(E31_QR_URL + "&", "parameters")
        self.assertNotRecognised(E31_QR_URL + "#fragment")
        self.assertNotRecognised(E31_QR_URL.replace("?", "?&"), "parameters")
        self.assertNotRecognised(
            E31_QR_URL.replace("MontoTotal=3950.00", "MontoTotal"), "parameters"
        )
        self.assertNotRecognised(FULL_PATH.rstrip("?"))

    def test_r32_values(self):
        """R32: each value must be valid, or the text is not recognised."""
        cases = {
            "RncEmisor": ["19900902", "1990090291", "1990090290000", "19900902X", ""],
            "RncComprador": ["19900901", "abc"],
            "ENCF": [
                "B0100000123",
                "E300000000101",
                "E3100000001",
                "E3100000001011",
                "e310000000101",
                "E350000000101",
                "E420000000101",
            ],
            "FechaEmision": ["31-02-2026", "2026-11-10", "10/11/2026", "1-11-2026"],
            "MontoTotal": ["3950.001", "3,950.00", "-3950.00", "3950.", ".50", "1e3"],
            "FechaFirma": [
                "10-11-2026",
                "10-11-2026%2025:15:00",
                "10-11-2026+09:15:00",
                "10-11-2026T09:15:00",
            ],
            "CodigoSeguridad": [
                "Xy7%2BpQ7",
                "Xy7p",
                "Xy7%20pQ",
                "Xy7%0ApQ",
                "Xy7p%C3%A9x",
            ],
        }
        original = dict(part.split("=", 1) for part in FULL_QUERY.split("&"))
        for name, values in cases.items():
            for value in values:
                query = "&".join(
                    f"{key}={value if key == name else current}"
                    for key, current in original.items()
                )
                self.assertNotRecognised(FULL_PATH + query, name)

    def test_r32_non_ascii_digits(self):
        """R32, R68: only ASCII digits count as digits."""
        arabic_indic = "".join(chr(0x0660 + int(digit)) for digit in "199009029")
        self.assertNotRecognised(
            E31_QR_URL.replace("199009029", arabic_indic), "characters"
        )
        self.assertNotRecognised(
            E31_QR_URL.replace("199009029", "%D9%A1%D9%A9%D9%A9009029"), "RncEmisor"
        )

    def test_r32_decoded_once(self):
        """R32: values are percent-decoded once, and "+" stays "+"."""
        # %252B decodes once to "%2B": 3 characters, so the code has 8.
        self.assertNotRecognised(
            E31_QR_URL.replace("Xy7%2BpQ", "Xy7%252BpQ"), "CodigoSeguridad"
        )
        result = qr.parse_dgii_qr(E31_QR_URL.replace("Xy7%2BpQ", "Xy7+pQ"))
        self.assertEqual(result.security_code, "Xy7+pQ")
        # A name can be percent-encoded too: it is decoded before it is compared.
        result = qr.parse_dgii_qr(E31_QR_URL.replace("ENCF=", "%45NCF="))
        self.assertEqual(result.fiscal_number, "E310000000101")
        self.assertNotRecognised(E31_QR_URL.replace("Xy7%2BpQ", "Xy7%ZZpQ"))

    def test_r68_hostile_text(self):
        """R68: control characters, spaces, non-ASCII and very long texts are not
        recognised, and nothing is fetched (the test base blocks sockets)."""
        for text in (
            E31_QR_URL.replace("ConsultaTimbre", "Consulta\nTimbre"),
            E31_QR_URL.replace("ConsultaTimbre", "Consulta\tTimbre"),
            "\x00" + E31_QR_URL,
            " " + E31_QR_URL,
            E31_QR_URL + " ",
            E31_QR_URL.replace("ecf.dgii", "ecf.dgіi"),  # Cyrillic і
            E31_QR_URL + "&" + "x" * 5000,
            "",
        ):
            self.assertNotRecognised(text)
        self.assertNotRecognised(None)
        self.assertNotRecognised(b"https://ecf.dgii.gov.do/")

    def test_r32_shown_text(self):
        """R32, R68: a text that is not recognised is listed with its control
        characters escaped and cut to 300 characters."""
        self.assertEqual(qr.shown_text(QR_EVIL_URL), QR_EVIL_URL)
        self.assertEqual(
            qr.shown_text("a\nb\x00c\u202ed\tz"), "a\\nb\\x00c\\u202ed\\tz"
        )
        shown = qr.shown_text("é" + "x" * 1000)
        self.assertEqual(len(shown), 300)
        self.assertTrue(shown.startswith("éxx"))
        # Escaping happens before the cut, so an escape is never half cut away.
        shown = qr.shown_text("x" * 298 + "\x00")
        self.assertEqual(len(shown), 298)
        self.assertEqual(qr.shown_text(""), "")
