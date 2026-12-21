import contextlib
import hashlib
import json
import socket
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

import xmlsec
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from lxml import etree
from requests.structures import CaseInsensitiveDict

from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME
from odoo.tools import mute_logger

from odoo.addons.l10n_do_ecf.tests.certificates import make_ca, make_certificate
from odoo.addons.l10n_do_ecf.tests.xmlsec_tools import sign as xmlsec_sign

from . import fixtures
from .common import RECEPTION, SEED, VALIDATE, ReceiverCommon

DO_TZ = timezone(timedelta(hours=-4))


class _RawResponse:
    """The parts of an HTTP/1.1 answer the tests read."""

    def __init__(self, data):
        head, _sep, body = data.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        self.status_code = int(lines[0].split()[1]) if lines[0] else 0
        self.headers = CaseInsensitiveDict(
            line.split(": ", 1) for line in lines[1:] if ": " in line
        )
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            content = b""
            while body:
                size, _sep, body = body.partition(b"\r\n")
                size = int(size.split(b";")[0] or b"0", 16)
                if not size:
                    break
                content += body[:size]
                body = body[size + 2 :]
            body = content
        self.content = body


F31_NAME = f"{fixtures.SUPPLIER_RNC}{fixtures.F31_ENCF}.xml"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReception(ReceiverCommon, HttpCase):
    """Acceptance tests 1-12 and 29: the reception service through HTTP."""

    def post(self, data, path=RECEPTION, token=None, headers=None, files=None):
        headers = dict(headers or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.env.flush_all()
        response = self.url_open(
            path,
            files=files if files is not None else {"xml": (F31_NAME, data, "text/xml")},
            headers=headers,
        )
        self.env.invalidate_all()
        return response

    def logs(self):
        return self.env["l10n_do_ecf.inbound_log"].search([], order="id")

    # ------------------------------------------------------------------
    # 1, 2: happy path and paths
    # ------------------------------------------------------------------

    def test_01_happy_path(self):
        """R4-R6, R8, R15-R17: a valid F31 is received and answered with a signed
        ARECF Estado 0; the record keeps the exact bytes and the receipt."""
        data = self.signed()
        response = self.post(data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["Content-Type"], "application/xml; charset=utf-8"
        )
        self.assertNotIn("session_id", response.headers.get("Set-Cookie", ""))
        detail = self.assertArecf(response.content, "0")
        self.assertEqual(detail.findtext("eNCF"), fixtures.F31_ENCF)
        answered = datetime.strptime(
            detail.findtext("FechaHoraAcuseRecibo"), "%d-%m-%Y %H:%M:%S"
        )
        now = datetime.now(DO_TZ).replace(tzinfo=None)
        self.assertLess(abs((now - answered).total_seconds()), 5)
        record = self.received_record()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.receipt_state, "received")
        self.assertEqual(record.xml_sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(self.attachment_bytes(record.xml_attachment_id), data)
        self.assertEqual(
            self.attachment_bytes(record.arecf_attachment_id), response.content
        )
        self.assertEqual(record.dgii_state, "pending")
        self.assertFalse(record.indentation_removed)

    def test_02_path_variants(self):
        """R4: any case, the accented spelling, and 405 for other methods."""
        data = self.signed()
        first = self.post(data, "/FE/Recepcion/API/ECF")
        self.assertEqual(first.status_code, 200)
        self.assertArecf(first.content, "0")
        second = self.post(data, "/fe/recepci%C3%B3n/api/ecf")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.content, first.content, "R14: a duplicate")
        self.assertEqual(len(self.received_record()), 1)
        response = self.url_open(RECEPTION)
        self.assertGenericError(response, 405)
        self.assertEqual(response.headers["Allow"], "POST")
        self.assertGenericError(self.url_open("/fe/otra/api/cosa"), 404)

    # ------------------------------------------------------------------
    # 3: malformed requests
    # ------------------------------------------------------------------

    def test_03_malformed_requests(self):
        """R5, R8, R26: request-shape and XML errors are the same 400."""
        values = fixtures.f31()
        del values["Encabezado"]["Emisor"]["RNCEmisor"]
        without_rnc = self.signed(values, check_xsd=False)
        self.env.flush_all()
        responses = [
            self.url_open(
                RECEPTION, data=b"<ECF/>", headers={"Content-Type": "text/xml"}
            ),
            self.post(None, files={"otro": ("a.xml", b"<ECF/>", "text/xml")}),
            self.post(b"not xml"),
            self.post(b"<?xml version='1.0'?><Factura><a>1</a></Factura>"),
            self.post(without_rnc),
            self.post(
                None,
                files=[
                    ("xml", ("a.xml", self.signed(), "text/xml")),
                    ("xml", ("b.xml", self.signed(), "text/xml")),
                ],
            ),
            self.post(b""),
        ]
        self.env.invalidate_all()
        for response in responses:
            body = self.assertGenericError(response, 400)
            self.assertEqual(body["mensaje"], "Solicitud no válida.")
            self.assertEqual(
                response.content.decode(),
                json.dumps(
                    {
                        "mensaje": "Solicitud no válida.",
                        "referencia": body["referencia"],
                    },
                    ensure_ascii=False,
                ),
            )
        self.assertFalse(self.env["l10n_do_ecf.received"].search([]))
        logs = self.logs()
        self.assertEqual(len(logs), len(responses))
        self.assertEqual(
            logs.mapped("reference"),
            [json.loads(r.content)["referencia"] for r in responses],
        )
        self.assertTrue(all(logs.mapped("internal_reason")))

    # ------------------------------------------------------------------
    # 4: wrong buyer and several companies
    # ------------------------------------------------------------------

    def test_04_wrong_buyer(self):
        """R8 step 8, R9: another buyer RNC gets code 4 from the only receiving
        company; with two, an unknown buyer is a plain 400; the second company
        answers for its own RNC."""
        values = fixtures.f31()
        values["Encabezado"]["Comprador"]["RNCComprador"] = fixtures.UNKNOWN_RNC
        data = self.signed(values)
        response = self.post(data)
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "1", "4")
        record = self.received_record()
        self.assertEqual(record.receipt_state, "not_received")
        self.run_cron()
        self.assertFalse(record.bill_id)

        other = self.setup_second_company()["company"]
        other.l10n_do_ecf_rcv_enabled = True
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000102"
        self.assertGenericError(self.post(self.signed(values)), 400)

        values["Encabezado"]["Comprador"]["RNCComprador"] = fixtures.OTHER_COMPANY_RNC
        response = self.post(self.signed(values))
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "0", company=other)
        self.assertEqual(
            self.received_record("E310000000102", company=other).receipt_state,
            "received",
        )

    # ------------------------------------------------------------------
    # 5: specification errors
    # ------------------------------------------------------------------

    def test_05_specification_errors(self):
        """R10, R11: XSD, e-NCF, type and signature-count errors."""
        values = fixtures.f31()
        values["Encabezado"]["Totales"]["MontoTotal"] = "abc"
        response = self.post(self.signed(values, check_xsd=False))
        self.assertArecf(response.content, "1", "1")
        record = self.received_record()
        self.assertIn("XSD", record.internal_reason)
        self.assertIn("MontoTotal", record.internal_reason)
        self.assertNotIn(b"MontoTotal", response.content)

        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E320000000101"
        response = self.post(self.signed(values))
        self.assertArecf(response.content, "1", "1")

        values = fixtures.f31()
        values["Encabezado"]["IdDoc"].update({"TipoeCF": "41", "eNCF": "E410000000101"})
        response = self.post(self.signed(values, check_xsd=False))
        self.assertArecf(response.content, "1", "1")

        root = etree.fromstring(self.signed())
        root.append(etree.fromstring(etree.tostring(root[-1])))
        response = self.post(etree.tostring(root, xml_declaration=True))
        self.assertArecf(response.content, "1", "2")

    # ------------------------------------------------------------------
    # 6: signatures
    # ------------------------------------------------------------------

    def _post_variant(self, data):
        response = self.post(data)
        self.assertEqual(response.status_code, 200)
        return response

    def test_06a_altered_after_signing(self):
        """R12.3: MontoTotal changed after signing is code 2."""
        data = self.signed().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06b_wrong_key(self):
        """R12.4: signed with another key, carrying the supplier's certificate."""
        data = self.signed(key=self.wrong_key, cert=self.wrong_cert)
        root = etree.fromstring(data)
        node = root.find(".//{http://www.w3.org/2000/09/xmldsig#}X509Certificate")
        node.text = self.signed().split(b"<X509Certificate>")[1].split(b"<")[0].decode()
        data = etree.tostring(root, xml_declaration=True, encoding="utf-8")
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06c_rsa_sha1(self):
        """R12.1: another signature algorithm is refused."""
        data = self.signed(method=xmlsec.Transform.RSA_SHA1)
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06d_expired_signer(self):
        """R12.5: a certificate whose validity ended before FechaHoraFirma."""
        _data, key, cert = make_certificate(
            serial_number="99920000029",
            common_name="Suministros Ficticios SRL",
            not_before=datetime(2025, 1, 1),
            not_after=datetime(2026, 11, 9),
        )
        data = self.signed(key=key, cert=cert)
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06e_reindented(self):
        """R13: signed compactly, indented with CRLF afterwards: received and
        flagged; the stored file is the indented original."""
        data = fixtures.reindent(self.signed())
        self.assertIn(b"\r\n  <Encabezado>", data)
        response = self._post_variant(data)
        self.assertArecf(response.content, "0")
        record = self.received_record()
        self.assertTrue(record.indentation_removed)
        self.assertEqual(self.attachment_bytes(record.xml_attachment_id), data)

    def test_06f_reindented_and_altered(self):
        """R13: text inside a value is never touched."""
        data = fixtures.reindent(self.signed()).replace(
            b"Resma de papel", b"Resma  de papel"
        )
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06g_c14n_transform(self):
        """R12.2: a C14N transform after the enveloped one is accepted."""
        data = self.signed(c14n_transform=True)
        self.assertArecf(self._post_variant(data).content, "0")

    # KeyInfo with the signer's chain (R12 check 4, acceptance test 6 g-k)

    def _chain(self):
        """A test root and intermediate CA and a supplier certificate issued by
        them (R63: made at test time)."""
        root = make_ca("Raiz Ficticia de Prueba")
        intermediate = make_ca("CA Intermedia Ficticia", issuer=root)
        _data, key, leaf = make_certificate(
            serial_number="99920000029",
            common_name="Suministros Ficticios SRL",
            issuer=intermediate,
        )
        return key, leaf, intermediate[1], root[1]

    def assertSigner(self, certificate):
        record = self.received_record()
        self.assertEqual(record.receipt_state, "received")
        self.assertEqual(record.signer_subject, certificate.subject.rfc4514_string())
        self.assertEqual(
            record.signer_fingerprint,
            certificate.fingerprint(hashes.SHA256()).hex().upper(),
        )

    def test_06h_chain_signer_first(self):
        """R12.4 (test 6g): KeyInfo holds the supplier certificate, then the
        intermediate, then the root: received, and the signer is the supplier."""
        key, leaf, intermediate, root = self._chain()
        data = fixtures.with_keyinfo(
            self.signed(key=key, cert=leaf), after=[intermediate, root]
        )
        self.assertArecf(self._post_variant(data).content, "0")
        self.assertSigner(leaf)

    def test_06i_chain_signer_last(self):
        """R12.4 (test 6h): root, intermediate, supplier: received, same signer."""
        key, leaf, intermediate, root = self._chain()
        data = fixtures.with_keyinfo(
            self.signed(key=key, cert=leaf), before=[root, intermediate]
        )
        self.assertArecf(self._post_variant(data).content, "0")
        self.assertSigner(leaf)

    def test_06j_chain_without_signer(self):
        """R12.4 (test 6i): only the intermediate and the root: code 2."""
        key, leaf, intermediate, root = self._chain()
        data = fixtures.with_keyinfo(
            self.signed(key=key, cert=leaf),
            after=[intermediate, root],
            drop_signer=True,
        )
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06k_too_many_certificates(self):
        """R12.4 (test 6j): the supplier certificate and ten more: code 2."""
        key, leaf, intermediate, _root = self._chain()
        data = fixtures.with_keyinfo(
            self.signed(key=key, cert=leaf), after=[intermediate] * 10
        )
        self.assertArecf(self._post_variant(data).content, "1", "2")
        # Nine more (ten in all) are still read.
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000102"
        data = fixtures.with_keyinfo(
            self.signed(values, key=key, cert=leaf), after=[intermediate] * 9
        )
        self.assertArecf(self._post_variant(data).content, "0")

    def test_06l_unreadable_certificate(self):
        """R12.4 (test 6k): every certificate must parse: code 2."""
        data = fixtures.with_keyinfo(self.signed(), after=["not base64"])
        self.assertArecf(self._post_variant(data).content, "1", "2")

    def test_06m_renewed_certificate(self):
        """R12.4: when two certificates on the same key verify, the signer is
        the first that is valid at FechaHoraFirma."""
        # Same key as the supplier's certificate, expired before the signature.
        old = (
            x509.CertificateBuilder()
            .subject_name(self.supplier_cert.subject)
            .issuer_name(self.supplier_cert.subject)
            .public_key(self.supplier_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime(2024, 1, 1))
            .not_valid_after(datetime(2025, 1, 1))
            .sign(self.supplier_key, hashes.SHA256())
        )
        data = fixtures.with_keyinfo(self.signed(), before=[old])
        self.assertArecf(self._post_variant(data).content, "0")
        self.assertSigner(self.supplier_cert)

    # ------------------------------------------------------------------
    # 7: duplicates
    # ------------------------------------------------------------------

    def test_07_duplicates(self):
        """R14: the same file gets the same receipt; another file with a
        received e-NCF gets code 3; refused records do not block."""
        data = self.signed()
        first = self.post(data)
        second = self.post(data)
        self.assertEqual(first.content, second.content)
        self.assertEqual(len(self.received_record()), 1)
        self.assertEqual(len(self.logs()), 2)
        self.run_cron()
        original = self.received_record()
        bill = original.bill_id
        self.assertTrue(bill)

        values = fixtures.f31()
        values["DetallesItems"]["Item"][1]["PrecioUnitarioItem"] = "1001.00"
        values["DetallesItems"]["Item"][1]["MontoItem"] = "1001.00"
        response = self.post(self.signed(values, check_xsd=False))
        self.assertArecf(response.content, "1", "3")
        records = self.received_record()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].receipt_state, "not_received")
        self.run_cron()
        self.assertFalse(records[0].bill_id)
        self.assertEqual(original.bill_id, bill)
        self.assertEqual(original.receipt_state, "received")

        refused = fixtures.f31()
        refused["Encabezado"]["IdDoc"]["eNCF"] = "E310000000200"
        refused["Encabezado"]["Totales"]["MontoTotal"] = "abc"
        refused_data = self.signed(refused, check_xsd=False)
        one = self.post(refused_data)
        two = self.post(refused_data)
        self.assertEqual(one.content, two.content)
        self.assertArecf(two.content, "1", "1")
        self.assertEqual(len(self.received_record("E310000000200")), 1)
        refused["Encabezado"]["Totales"]["MontoTotal"] = "3950.00"
        self.assertArecf(self.post(self.signed(refused)).content, "0")

    # ------------------------------------------------------------------
    # 8: authentication
    # ------------------------------------------------------------------

    def _token(self, accept="application/xml"):
        seed = self.url_open(SEED)
        self.assertEqual(seed.status_code, 200)
        signed_seed = xmlsec_sign(
            etree.fromstring(seed.content), self.supplier_key, self.supplier_cert
        )
        response = self.url_open(
            VALIDATE,
            files={"xml": ("semilla.xml", signed_seed, "text/xml")},
            headers={"Accept": accept},
        )
        return response, signed_seed

    def test_08_authentication(self):
        """R7, R20, R21: Bearer tokens of the issuer's seed validation; XML answer
        on request; single-use seeds; expired tokens refused."""
        self.company.l10n_do_ecf_inbound_auth = True
        data = self.signed()
        response = self.post(data)
        self.assertGenericError(response, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.assertFalse(self.received_record())

        response, signed_seed = self._token()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("application/xml"))
        answer = etree.fromstring(response.content)
        self.assertEqual(answer.tag, "RespuestaAutenticacion")
        token = answer.findtext("token")
        self.assertTrue(
            token and answer.findtext("expira") and answer.findtext("expedido")
        )
        again = self.url_open(
            VALIDATE, files={"xml": ("semilla.xml", signed_seed, "text/xml")}
        )
        self.assertGenericError(again, 400)

        response = self.post(data, token=token)
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "0")

        # R20: tokens are tied to the certificate that obtained them (issuer R70a).
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000103"
        other = self.signed(values, key=self.wrong_key, cert=self.wrong_cert)
        self.assertGenericError(self.post(other, token=token), 401)

        seed = self.env["l10n_do_ecf.seed"].sudo().search([("token", "=", token)])
        seed.token_expires_at = fields.Datetime.now() - timedelta(minutes=1)
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000104"
        self.assertGenericError(self.post(self.signed(values), token=token), 401)

    def test_08c_token_with_chain(self):
        """R7, R8 step 6, R12.4, R20: with authentication on, a document whose
        KeyInfo carries the signer and its chain is tied to the token of the
        signer's certificate."""
        self.company.l10n_do_ecf_inbound_auth = True
        response, _seed = self._token()
        token = etree.fromstring(response.content).findtext("token")
        _key, _leaf, intermediate, root = self._chain()
        data = fixtures.with_keyinfo(self.signed(), before=[root, intermediate])
        response = self.post(data, token=token)
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "0")
        # A certificate of the chain is not the signer (the token's certificate
        # placed before the real signer of another key does not count).
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000102"
        other = fixtures.with_keyinfo(
            self.signed(values, key=self.wrong_key, cert=self.wrong_cert),
            before=[self.supplier_cert],
        )
        self.assertGenericError(self.post(other, token=token), 401)

    def test_08b_json_token(self):
        """R20: without an XML Accept header the token comes as JSON."""
        self.company.l10n_do_ecf_inbound_auth = True
        response, _seed = self._token(accept="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(json.loads(response.content)), {"token", "expira", "expedido"}
        )

    # ------------------------------------------------------------------
    # 9: the company cannot sign
    # ------------------------------------------------------------------

    def _set_certificate_end(self, moment):
        certificate = self.company.l10n_do_ecf_certificate_id
        self.env.cr.execute(
            "UPDATE certificate_certificate SET date_end = %s WHERE id = %s",
            (moment, certificate.id),
        )
        self.env.invalidate_all()

    def test_09_company_cannot_sign(self):
        """R17: no usable certificate: 503, unanswered record, activity for the
        accounting managers; the same file later gets its receipt."""
        end = self.company.l10n_do_ecf_certificate_id.date_end
        self._set_certificate_end(fields.Datetime.now() - timedelta(days=1))
        data = self.signed()
        response = self.post(data)
        self.assertGenericError(response, 503)
        record = self.received_record()
        self.assertEqual(record.receipt_state, "unanswered")
        self.assertFalse(record.arecf_attachment_id)
        self.assertTrue(record.activity_ids)
        self.assertTrue(
            all(
                user.has_group("account.group_account_manager")
                for user in record.activity_ids.user_id
            )
        )
        self._set_certificate_end(end)
        response = self.post(data)
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "0")
        self.assertEqual(len(self.received_record()), 1)
        self.assertEqual(self.received_record().receipt_state, "received")

    # ------------------------------------------------------------------
    # 10, 11: limits
    # ------------------------------------------------------------------

    def test_10_rate_limits(self):
        """R23, R24: per-IP limits, Retry-After, and the failure block."""
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param("l10n_do_ecf_receiver.rate_limit_reception_minute", "3")
        data = self.signed()
        for _i in range(3):
            self.assertEqual(self.post(data).status_code, 200)
        response = self.post(data)
        self.assertGenericError(response, 429)
        self.assertGreaterEqual(int(response.headers["Retry-After"]), 1)
        # Another IP is counted apart.
        Log = self.env["l10n_do_ecf.inbound_log"]
        self.assertEqual(
            Log._retry_after("reception", "192.0.2.10", fields.Datetime.now()), 0
        )
        self.assertGreaterEqual(
            Log._retry_after("reception", "127.0.0.1", fields.Datetime.now()), 1
        )

    def test_10b_failure_block(self):
        """R23: twenty failures in ten minutes block the IP on every service."""
        for _i in range(20):
            self.assertGenericError(self.post(b"not xml"), 400)
        self.assertGenericError(self.post(b"not xml"), 429)
        self.assertGenericError(self.post(self.signed()), 429)
        self.assertGenericError(self.url_open(SEED), 429)
        Log = self.env["l10n_do_ecf.inbound_log"]
        later = fields.Datetime.now() + timedelta(minutes=14)
        self.assertGreaterEqual(Log._retry_after("seed", "127.0.0.1", later), 1)
        much_later = fields.Datetime.now() + timedelta(minutes=16)
        self.assertEqual(Log._retry_after("seed", "127.0.0.1", much_later), 0)

    def test_11_size_limits(self):
        """R25: bodies over the limit are refused 413 before they are parsed."""
        big = b"<" + b"a" * (10 * 1024 * 1024 + 1)
        with patch(
            "odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck.parse_inbound"
        ) as parser:
            response = self.url_open(
                RECEPTION, data=big, headers={"Content-Type": "application/xml"}
            )
            self.assertGenericError(response, 413)
            parser.assert_not_called()
        self.assertFalse(self.env["l10n_do_ecf.received"].search([]))
        self.company.l10n_do_ecf_inbound_auth = True
        response = self.url_open(
            VALIDATE,
            files={"xml": ("semilla.xml", b"x" * (70 * 1024), "text/xml")},
        )
        self.assertGenericError(response, 413)

    def _chunked(self, path, body, content_type, chunk=64 * 1024):
        """POST `body` with Transfer-Encoding: chunked and no Content-Length
        (test 11: 64 KiB chunks), on a socket of its own: the whole request is
        written before the answer is read, as a server that refuses early may
        close the connection while a chunk-by-chunk client is still sending."""
        self.env.flush_all()
        url = urlsplit(self.base_url())
        payload = b"".join(
            b"%x\r\n" % len(body[start : start + chunk])
            + body[start : start + chunk]
            + b"\r\n"
            for start in range(0, len(body), chunk)
        )
        self.cr.flush()
        self.cr.clear()
        with self.allow_requests():
            # The test server only serves requests with the current test key.
            head = (
                f"POST {path} HTTP/1.1\r\nHost: {url.netloc}\r\n"
                f"Content-Type: {content_type}\r\nTransfer-Encoding: chunked\r\n"
                f"Cookie: {TEST_CURSOR_COOKIE_NAME}={self.http_request_key}\r\n"
                "Connection: close\r\n\r\n"
            ).encode()
            received = self._socket_exchange(url, head + payload + b"0\r\n\r\n")
        self.env.invalidate_all()
        return _RawResponse(received)

    @staticmethod
    def _socket_exchange(url, request):
        received = b""
        with socket.create_connection((url.hostname, url.port), timeout=30) as sock:
            # The server may close the connection early (R8 size limit): that is
            # the behaviour under test, so a reset is expected here.
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                sock.sendall(request)
            with contextlib.suppress(ConnectionResetError):
                while True:
                    data = sock.recv(65536)
                    if not data:
                        break
                    received += data
        return received

    @staticmethod
    def _multipart(name, data, boundary="limite-ficticio-0001"):
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="xml"; '
            f'filename="{name}"\r\nContent-Type: text/xml\r\n\r\n'
        ).encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        return head + data + tail, f"multipart/form-data; boundary={boundary}"

    def test_11b_size_limits_chunked(self):
        """R25 (test 11): without Content-Length the limit holds while the body
        is read: over 10 MiB is 413, nothing stored, nothing parsed; a chunked
        F31 is received; 70 KiB chunked to seed validation is 413."""
        big = b"<" + b"a" * (10 * 1024 * 1024 + 1)
        multipart, multipart_type = self._multipart(F31_NAME, big)
        with patch(
            "odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck.parse_inbound"
        ) as parser:
            self.assertGenericError(
                self._chunked(RECEPTION, multipart, multipart_type), 413
            )
            self.assertGenericError(
                self._chunked(RECEPTION, big, "application/xml"), 413
            )
            parser.assert_not_called()
        self.assertFalse(self.env["l10n_do_ecf.received"].search([]))
        body, content_type = self._multipart(F31_NAME, self.signed())
        response = self._chunked(RECEPTION, body, content_type)
        self.assertEqual(response.status_code, 200)
        self.assertArecf(response.content, "0")
        self.company.l10n_do_ecf_inbound_auth = True
        body, content_type = self._multipart("semilla.xml", b"x" * (70 * 1024))
        self.assertGenericError(self._chunked(VALIDATE, body, content_type), 413)

    # ------------------------------------------------------------------
    # 12: no leaks
    # ------------------------------------------------------------------

    def test_12_no_leaks(self):
        """R26, R27: DOCTYPEs are refused, entity bombs cost nothing, and
        unexpected errors answer a bare 503."""
        external = (
            b'<?xml version="1.0"?><!DOCTYPE ECF [<!ENTITY x SYSTEM '
            b'"file:///etc/passwd">]><ECF>&x;</ECF>'
        )
        response = self.post(external)
        self.assertGenericError(response, 400)
        self.assertNotIn(b"root:", response.content)
        entities = ['<!ENTITY lol0 "lol">'] + [
            f'<!ENTITY lol{i} "{f"&lol{i - 1};" * 10}">' for i in range(1, 10)
        ]
        laughs = (
            f'<?xml version="1.0"?><!DOCTYPE lolz [{"".join(entities)}]>'
            "<ECF>&lol9;</ECF>"
        ).encode()
        started = time.monotonic()
        self.assertGenericError(self.post(laughs), 400)
        self.assertLess(time.monotonic() - started, 2)
        with (
            patch(
                "odoo.addons.l10n_do_ecf_receiver.models.l10n_do_ecf_received."
                "L10nDoEcfReceived._receive_inbound",
                side_effect=RuntimeError("boom in /opt/odoo"),
            ),
            mute_logger("odoo.addons.l10n_do_ecf_receiver.controllers.main"),
        ):
            response = self.post(self.signed())
        self.assertGenericError(response, 503)
        text = response.content.decode()
        for leak in (
            "Traceback",
            "odoo",
            self.env.cr.dbname,
            self.company.name,
            "boom",
        ):
            self.assertNotIn(leak, text)

    # ------------------------------------------------------------------
    # 29: log
    # ------------------------------------------------------------------

    def test_29_log(self):
        """R29: one line per request with its status; never the token or the
        body."""
        self.post(self.signed())
        self.env.flush_all()
        self.url_open(RECEPTION, data=b"<ECF/>", headers={"Content-Type": "text/xml"})
        self.company.l10n_do_ecf_inbound_auth = True
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000105"
        self.post(self.signed(values), token="secreto-que-no-existe")
        logs = self.logs()
        self.assertEqual(logs.mapped("http_status"), [200, 400, 401])
        self.assertEqual(logs[0].verdict, "received")
        self.assertEqual(logs[0].encf, fixtures.F31_ENCF)
        self.assertEqual(logs[0].company_id, self.company)
        for log in logs:
            dumped = json.dumps(log.read()[0], default=str)
            self.assertNotIn("secreto-que-no-existe", dumped)
            self.assertNotIn("Resma de papel", dumped)
