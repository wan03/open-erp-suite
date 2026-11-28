import json
from datetime import timedelta
from unittest.mock import patch

from lxml import etree

from odoo import fields
from odoo.tests import HttpCase, tagged

from ..tools import xmldsig, xmltools
from . import xmlsec_tools
from .certificates import make_certificate
from .common import EcfCommon

APPROVAL = "/fe/aprobacioncomercial/api/ecf"
SEED = "/fe/autenticacion/api/semilla"
VALIDATE = "/fe/autenticacion/api/validacioncertificado"
REFUSED = "documento no aceptado"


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
        self,
        total="1280.00",
        estado="2",
        reason="Precio incorrecto",
        broken=False,
        key=None,
        cert=None,
        encf=None,
    ):
        root = etree.Element("ACECF")
        detail = etree.SubElement(root, "DetalleAprobacionComercial")
        values = [
            ("Version", "1.0"),
            ("RNCEmisor", "131000001"),
            ("eNCF", encf or self.document.encf),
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
        data = xmlsec_tools.sign(root, key or self.buyer_key, cert or self.buyer_cert)
        if broken:
            data = data.replace(b"Precio incorrecto", b"Precio incorrectO")
        return data

    def assertRefused(self, response, label=None):
        """R70b: every refusal is the same HTTP 400 with the same fixed text.

        With l10n_do_ecf_receiver installed, that module wraps these services and
        its R26 replaces the text by its fixed JSON body for every HTTP 400 (only
        the random reference differs between answers)."""
        self.assertEqual(response.status_code, 400, label)
        if "l10n_do_ecf_receiver" not in self.env.registry._init_modules:
            self.assertEqual(response.text, REFUSED, label)
            return
        body = json.loads(response.text)
        self.assertEqual(set(body), {"mensaje", "referencia"}, label)
        self.assertEqual(body["mensaje"], "Solicitud no válida.", label)
        self.assertEqual(len(body["referencia"]), 12, label)

    def _post(self, data, path=APPROVAL, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        self.env.flush_all()
        response = self.url_open(
            path,
            files={"xml": ("131000002E310000000001.xml", data, "text/xml")},
            headers=headers,
        )
        self.env.invalidate_all()
        return response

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
        """R69, R70b: a different total or a broken signature -> HTTP 400 with the
        fixed text, nothing stored."""
        wrong_total = f"{float(self.document.total_text) + 1:.2f}"
        self.assertRefused(self._post(self._acecf(total=wrong_total)))
        self.assertRefused(
            self._post(self._acecf(total=self.document.total_text, broken=True))
        )
        self.assertFalse(self.document.acecf_attachment_id)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.document.response_ids)

    def test_r70b_every_refusal_is_the_same(self):
        """R70b: every refusal under R69 is the same HTTP 400 with the same text;
        parser and XSD errors are not sent back."""
        total = self.document.total_text
        bodies = {
            "unparsable": b"<ACECF><no-cierra>",
            "entities": b'<!DOCTYPE a [<!ENTITY e "x">]><ACECF>&e;</ACECF>',
            "not ACECF": xmlsec_tools.sign(
                etree.fromstring(b"<ARECF><Version>1.0</Version></ARECF>"),
                self.buyer_key,
                self.buyer_cert,
            ),
            "XSD": self._acecf(total=total, estado="7"),
            "signature": self._acecf(total=total, broken=True),
            "total": self._acecf(total=f"{float(total) + 1:.2f}"),
            "e-NCF": self._acecf(total=total, encf="E310000009999"),
        }
        for label, body in bodies.items():
            self.assertRefused(self._post(body), label)
        self.assertFalse(self.document.acecf_attachment_id)

    def test_r70a_untrusted_signer_waits_for_review(self):
        """R70a: a validly signed ACECF whose certificate is not the buyer's is
        answered 200, stored for review with its signer, and changes nothing
        until a user accepts it."""
        _data, key, cert = make_certificate(
            serial_number="00100000009", common_name="Firmante Desconocido"
        )
        data = self._acecf(
            total=self.document.total_text, estado="1", key=key, cert=cert
        )
        response = self._post(data)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.document.acecf_attachment_id)
        review = self.document.response_ids
        self.assertEqual(review.state, "pending_review")
        self.assertEqual(review.kind, "acecf")
        self.assertEqual(review.estado, "1")
        self.assertEqual(review.signer_serial, "00100000009")
        self.assertIn("Firmante Desconocido", review.signer_subject)
        self.assertEqual(
            review.signer_fingerprint, xmldsig.certificate_fingerprint(cert)
        )
        self.assertTrue(
            self.move.activity_ids.filtered(
                lambda a: a.summary == "Buyer response to review"
            )
        )
        review.action_accept_and_trust()
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")
        self.assertTrue(self.document.acecf_attachment_id)
        self.assertEqual(
            self.partner_a.l10n_do_ecf_trusted_certificate_ids.fingerprint,
            xmldsig.certificate_fingerprint(cert),
        )
        # Now trusted for this buyer: the next ACECF applies at once.
        refusal = self._acecf(total=self.document.total_text, key=key, cert=cert)
        self.assertEqual(self._post(refusal).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertEqual(len(self.document.response_ids), 1)

    def test_r70a_rejected_review_changes_nothing(self):
        """R70a: rejecting a response leaves the approval state unchanged."""
        _data, key, cert = make_certificate(serial_number="00100000009")
        self._post(self._acecf(total=self.document.total_text, key=key, cert=cert))
        review = self.document.response_ids
        review.action_reject()
        self.assertEqual(review.state, "rejected")
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.partner_a.l10n_do_ecf_trusted_certificate_ids)

    def test_r68_paths_are_case_insensitive(self):
        """R68: /FE/AprobacionComercial/api/ECF behaves the same."""
        response = self._post(
            self._acecf(total=self.document.total_text, estado="1"),
            path="/FE/AprobacionComercial/api/ECF",
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def _signed_seed(self, key=None, cert=None):
        self.env.flush_all()
        response = self.url_open(SEED)
        self.assertEqual(response.status_code, 200)
        seed = etree.fromstring(response.content)
        return xmlsec_tools.sign(seed, key or self.buyer_key, cert or self.buyer_cert)

    def _validate(self, signed):
        self.env.flush_all()
        response = self.url_open(
            "/FE/Autenticacion/api/ValidacionCertificado",
            files={"xml": ("semilla.xml", signed, "text/xml")},
        )
        self.env.invalidate_all()
        return response

    def _token(self, tamper=False, key=None, cert=None):
        signed = self._signed_seed(key, cert)
        if tamper:
            signed = signed.replace(b"<valor>", b"<valor>x")
        return self._validate(signed)

    def _seed_record(self, signed):
        self.env.invalidate_all()
        value = etree.fromstring(signed).findtext("valor")
        return self.env["l10n_do_ecf.seed"].sudo().search([("value", "=", value)])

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

    def test_r70a_token_bound_to_its_certificate(self):
        """R70a: a token only posts documents signed by the certificate that
        obtained it; otherwise the refusal is the fixed HTTP 400 (R70b)."""
        self.company.l10n_do_ecf_inbound_auth = True
        _data, other_key, other_cert = make_certificate(serial_number="131000002")
        token = json.loads(self._token(key=other_key, cert=other_cert).text)["token"]
        data = self._acecf(total=self.document.total_text, estado="1")
        self.assertRefused(self._post(data, token=token))
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        data = self._acecf(
            total=self.document.total_text, estado="1", key=other_key, cert=other_cert
        )
        self.assertEqual(self._post(data, token=token).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def test_r70_seed_rules(self):
        """R70, issue #11: an expired seed, a reused seed and an expired token are
        refused."""
        self.company.l10n_do_ecf_inbound_auth = True
        expired = self._signed_seed()
        seed = self._seed_record(expired).sudo()
        seed.issued_at = fields.Datetime.now() - timedelta(minutes=6)
        self.assertRefused(self._validate(expired))
        signed = self._signed_seed()
        self.assertEqual(self._validate(signed).status_code, 200)
        self.assertRefused(self._validate(signed))
        token = self._seed_record(signed).sudo().token
        data = self._acecf(total=self.document.total_text, estado="1")
        self._seed_record(signed).sudo().token_expires_at = (
            fields.Datetime.now() - timedelta(seconds=1)
        )
        self.assertEqual(self._post(data, token=token).status_code, 401)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)

    def test_r68_no_seed_without_inbound_authentication(self):
        """Issue #11: the seed and validation services answer 404 when no company
        has inbound authentication on."""
        self.assertFalse(self.company.l10n_do_ecf_inbound_auth)
        self.assertEqual(self.url_open(SEED).status_code, 404)
        self.assertFalse(self.env["l10n_do_ecf.seed"].sudo().search([]))
        response = self.url_open(
            VALIDATE, files={"xml": ("s.xml", b"<a/>", "text/xml")}
        )
        self.assertEqual(response.status_code, 404)

    def test_r68_seeds_capped_per_ip(self):
        """Issue #11: at most 10 seeds per client IP and minute."""
        self.company.l10n_do_ecf_inbound_auth = True
        statuses = [self.url_open(SEED).status_code for _i in range(11)]
        self.assertEqual(statuses, [200] * 10 + [429])
        self.env["l10n_do_ecf.seed"].sudo().search([]).issued_at = (
            fields.Datetime.now() - timedelta(minutes=2)
        )
        self.assertEqual(self.url_open(SEED).status_code, 200)

    def test_r70_cron_deletes_expired_seeds_and_tokens(self):
        """Issue #11: the scheduled action deletes seeds that can no longer be
        validated and tokens past their expiry, and keeps the others."""
        Seed = self.env["l10n_do_ecf.seed"].sudo()
        now = fields.Datetime.now()
        old_seed, fresh_seed, old_token, live_token = Seed.create(
            [
                {"value": "a", "issued_at": now - timedelta(minutes=6)},
                {"value": "b", "issued_at": now - timedelta(minutes=1)},
                {
                    "value": "c",
                    "issued_at": now - timedelta(hours=2),
                    "used": True,
                    "token": "t-old",
                    "token_expires_at": now - timedelta(minutes=1),
                },
                {
                    "value": "d",
                    "issued_at": now - timedelta(minutes=30),
                    "used": True,
                    "token": "t-live",
                    "token_expires_at": now + timedelta(minutes=30),
                },
            ]
        )
        cron = self.env.ref("l10n_do_ecf.ir_cron_delete_expired_seeds")
        self.assertEqual(cron.code, "model._cron_delete_expired()")
        Seed._cron_delete_expired()
        self.assertFalse(old_seed.exists())
        self.assertFalse(old_token.exists())
        self.assertTrue(fresh_seed.exists())
        self.assertTrue(live_token.exists())

    def test_inbound_body_over_1_mib_refused_before_parsing(self):
        """Issue #11: uploads larger than 1 MiB are refused before any parsing."""
        self.company.l10n_do_ecf_inbound_auth = True
        big = b"<ACECF>" + b" " * (1024 * 1024) + b"</ACECF>"
        self.env.flush_all()
        with patch.object(xmltools, "parse", wraps=xmltools.parse) as parse:
            for path in (APPROVAL, VALIDATE):
                response = self.url_open(
                    path,
                    files={"xml": ("big.xml", big, "text/xml")},
                    headers={"Authorization": "Bearer x"},
                )
                self.assertEqual(response.status_code, 413, path)
            self.assertFalse(parse.called, "nothing was parsed")
            # A body just under the limit is read and parsed as usual.
            small = self._acecf(total=self.document.total_text, estado="1")
            self.assertEqual(self._post(small).status_code, 401, "token required")
            self.assertTrue(parse.called)
