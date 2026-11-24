import json

from lxml import etree

from odoo import fields
from odoo.tests import HttpCase, tagged

from .certificates import make_certificate
from .common import EcfCommon
from .independent_verifier import sign_with_key

APPROVAL = "/fe/aprobacioncomercial/api/ecf"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestInboundServices(EcfCommon, HttpCase):
    """R68-R71, acceptance 18 (HTTP calls to the controllers)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.create_range("31", 1, 100, "2099-12-31")
        _data, cls.buyer_key, cls.buyer_cert = make_certificate(
            serial_number="131000002", common_name="Comprador Ficticio"
        )

    def setUp(self):
        super().setUp()
        self.move = self.make_invoice(date=fields.Date.today(), send=True)
        self.assertEqual(self.move.l10n_do_ecf_state, "accepted")
        self.document = self.move.l10n_do_ecf_document_id

    def _acecf(
        self, total="1280.00", estado="2", reason="Precio incorrecto", broken=False
    ):
        root = etree.Element("ACECF")
        detail = etree.SubElement(root, "DetalleAprobacionComercial")
        values = [
            ("Version", "1.0"),
            ("RNCEmisor", "131000001"),
            ("eNCF", self.document.encf),
            ("FechaEmision", self.document.issue_date.strftime("%d-%m-%Y")),
            ("MontoTotal", total),
            ("RNCComprador", "131000002"),
            ("Estado", estado),
        ]
        if estado == "2":
            values.append(("DetalleMotivoRechazo", reason))
        values.append(("FechaHoraAprobacionComercial", "15-06-2026 10:00:00"))
        for tag, text in values:
            etree.SubElement(detail, tag).text = text
        data = sign_with_key(root, self.buyer_key, self.buyer_cert)
        if broken:
            data = data.replace(b"Precio incorrecto", b"Precio incorrectO")
        return data

    def _post(self, data, path=APPROVAL, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        return self.url_open(
            path,
            files={"xml": ("131000002E310000000001.xml", data, "text/xml")},
            headers=headers,
        )

    def test_r69_r71_refusal_accepted(self):
        """R69, R71: a valid ACECF is stored; a refusal is shown with an activity."""
        response = self._post(self._acecf(total=self.document.total_text))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertEqual(self.move.l10n_do_ecf_approval_reason, "Precio incorrecto")
        self.assertTrue(self.document.acecf_attachment_id)
        self.assertTrue(
            self.move.activity_ids.filtered(lambda a: "credit note" in (a.note or ""))
        )

    def test_r69_mismatch_and_bad_signature(self):
        """R69: a different total or a broken signature -> HTTP 400, nothing stored."""
        wrong_total = f"{float(self.document.total_text) + 1:.2f}"
        response = self._post(self._acecf(total=wrong_total))
        self.assertEqual(response.status_code, 400)
        self.assertIn("MontoTotal", response.text)
        response = self._post(self._acecf(total=self.document.total_text, broken=True))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.document.acecf_attachment_id)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)

    def test_r68_paths_are_case_insensitive(self):
        """R68: /FE/AprobacionComercial/api/ECF behaves the same."""
        response = self._post(
            self._acecf(total=self.document.total_text, estado="1"),
            path="/FE/AprobacionComercial/api/ECF",
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def _token(self, tamper=False):
        response = self.url_open("/fe/autenticacion/api/semilla")
        self.assertEqual(response.status_code, 200)
        seed = etree.fromstring(response.content)
        signed = sign_with_key(seed, self.buyer_key, self.buyer_cert)
        if tamper:
            signed = signed.replace(b"<valor>", b"<valor>x")
        response = self.url_open(
            "/FE/Autenticacion/api/ValidacionCertificado",
            files={"xml": ("semilla.xml", signed, "text/xml")},
        )
        return response

    def test_r70_inbound_authentication(self):
        """R70, acceptance 18: with authentication on, a token is required."""
        self.company.l10n_do_ecf_inbound_auth = True
        data = self._acecf(total=self.document.total_text, estado="1")
        self.assertEqual(self._post(data).status_code, 401)
        refused = self._token(tamper=True)
        self.assertEqual(refused.status_code, 400)
        response = self._token()
        self.assertEqual(response.status_code, 200, response.text)
        token = json.loads(response.text)["token"]
        self.assertEqual(self._post(data, token=token).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")
