"""A fake DGII (and fake electronic buyer) for the tests (spec R103).

It follows the request and response shapes of the spec's Integrations section. It
receives the real `requests.PreparedRequest` that the module builds, so multipart
encoding, headers and tokens are exercised; no network is used.
"""

import email
import email.policy
import json
from collections import defaultdict, deque
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import requests
from lxml import etree
from urllib3.exceptions import MaxRetryError, NewConnectionError, ProtocolError

from odoo import fields

from . import xmlsec_tools

DGII_HOSTS = ("ecf.dgii.gov.do", "fc.dgii.gov.do")
BUYER_HOST = "buyer.example"


def make_response(request, status=200, body=b"", content_type="application/json"):
    response = requests.Response()
    response.status_code = status
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
    elif isinstance(body, str):
        body = body.encode()
    response._content = body
    response.headers["Content-Type"] = content_type
    response.encoding = "utf-8"
    response.url = request.url
    response.request = request
    return response


def connection_refused(url="https://ecf.dgii.gov.do/"):
    """What requests raises when the TCP connection cannot be opened."""
    return requests.exceptions.ConnectionError(
        MaxRetryError(
            None,
            url,
            NewConnectionError(
                None,
                "Failed to establish a new connection: [Errno 111] Connection refused",
            ),
        )
    )


def connection_dropped():
    """What requests raises when the server drops the connection after the request
    was sent (the outcome is unknown, R52)."""
    return requests.exceptions.ConnectionError(
        ProtocolError(
            "Connection aborted.",
            ConnectionResetError(104, "Connection reset by peer"),
        )
    )


def parse_multipart(request):
    """Return {field: (filename, content type, bytes)} of a multipart body."""
    content_type = request.headers.get("Content-Type", "")
    message = email.message_from_bytes(
        f"Content-Type: {content_type}\r\n\r\n".encode() + (request.body or b""),
        policy=email.policy.HTTP,
    )
    parts = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        parts[name] = (
            part.get_filename(),
            part.get_content_type(),
            part.get_payload(decode=True),
        )
    return parts


class FakeDgii:
    """State and behaviour of the fake services; tests tweak the attributes."""

    def __init__(self):
        # Certificates whose holders may sign seeds (kept across resets).
        self.issuer_certificates = []
        self.reset()

    def reset(self):
        self.calls = []
        self.seeds = {}
        self.tokens = {}
        self.token_counter = 0
        self.refuse_connections = False
        self.timeouts = defaultdict(int)  # operation -> number of timeouts to raise
        self.errors = defaultdict(deque)  # operation -> exceptions to raise, in order
        self.unauthorized = defaultdict(int)  # operation -> number of 401 to answer
        self.reception = deque()  # queued answers of the e-CF reception
        self.status = deque()  # queued status answers
        self.trackids = None  # (status, body) of consultatrackids
        self.rfce = deque()
        self.rfce_query = None
        self.directory = {}  # rnc -> (status, body)
        self.anecf = None  # (status, body)
        self.received = []  # signed bytes received by the reception
        self.buyer_received = []
        self.buyer_key = None
        self.buyer_certificate = None
        self.buyer_chain = ()  # R70a: CA certificates the buyer adds to KeyInfo
        # FechaHoraAcuseRecibo (GMT-4): a minute before the tests' clock, 12:00 UTC
        # (R70a.4: a signing time more than 5 minutes after receipt is not trusted).
        self.buyer_signed_at = "15-06-2026 07:59:00"
        self.buyer_estado = "0"
        self.buyer_broken_signature = False
        self.buyer_requires_auth = False
        self.buyer_tokens = set()
        self.buyer_down = 0  # number of transport failures of the buyer
        self.track_counter = 0

    # ------------------------------------------------------------------
    # Helpers for the assertions
    # ------------------------------------------------------------------

    def count(self, operation):
        return sum(1 for call in self.calls if call["operation"] == operation)

    def operations(self):
        return [call["operation"] for call in self.calls]

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def handle(self, request):
        url = urlsplit(request.url)
        path = url.path
        operation = self._operation(url.hostname, path)
        self.calls.append(
            {
                "operation": operation,
                "method": request.method,
                "url": request.url,
                "headers": dict(request.headers),
                "query": parse_qs(url.query),
            }
        )
        if self.refuse_connections:
            raise connection_refused(request.url)
        if self.errors[operation]:
            raise self.errors[operation].popleft()
        if self.timeouts[operation]:
            self.timeouts[operation] -= 1
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=30)")
        if operation.startswith("buyer_") and self.buyer_down:
            self.buyer_down -= 1
            raise connection_refused(request.url)
        if operation in ("seed", "validate") or operation.startswith("buyer_"):
            return getattr(self, f"_{operation}")(request)
        if self.unauthorized[operation]:
            self.unauthorized[operation] -= 1
            return make_response(request, 401, b"", "text/plain")
        if not self._authorized(request):
            return make_response(request, 401, b"", "text/plain")
        return getattr(self, f"_{operation}")(request)

    def _operation(self, host, path):
        if host == BUYER_HOST:
            if path.endswith("/fe/autenticacion/api/semilla"):
                return "buyer_seed"
            if path.endswith("/fe/autenticacion/api/validacioncertificado"):
                return "buyer_validate"
            return "buyer_reception"
        routes = (
            ("/autenticacion/api/autenticacion/semilla", "seed"),
            ("/autenticacion/api/autenticacion/validarsemilla", "validate"),
            ("/recepcion/api/facturaselectronicas", "reception"),
            ("/consultaresultado/api/consultas/estado", "status"),
            ("/consultatrackids/api/trackids/consulta", "trackids"),
            ("/recepcionfc/api/recepcion/ecf", "rfce"),
            ("/consultarfce/api/Consultas/Consulta", "rfce_query"),
            ("/consultadirectorio/api/consultas/obtenerdirectorioporrnc", "directory"),
            ("/anulacionrangos/api/operaciones/anularrango", "anecf"),
        )
        for suffix, operation in routes:
            if path.endswith(suffix):
                return operation
        raise AssertionError(f"Unexpected DGII path {path}")

    def _authorized(self, request):
        header = request.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else None
        expiry = self.tokens.get(token)
        return bool(expiry and expiry > fields.Datetime.now())

    def environment(self, request):
        return urlsplit(request.url).path.split("/")[1]

    # ------------------------------------------------------------------
    # Authentication (R45)
    # ------------------------------------------------------------------

    def _seed(self, request):
        value = f"seed-{len(self.seeds) + 1}"
        self.seeds[value] = self.environment(request)
        body = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<SemillaModel xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n'
            f"  <valor>{value}</valor>\n"
            "  <fecha>2026-06-15T08:00:00.000-04:00</fecha>\n"
            "</SemillaModel>"
        )
        return make_response(request, 200, body, "text/xml")

    def _validate(self, request):
        parts = parse_multipart(request)
        filename, content_type, data = parts["xml"]
        assert filename.endswith(".xml") and content_type == "text/xml"
        root = etree.fromstring(data)
        value = root.findtext("valor")
        if value not in self.seeds or not xmlsec_tools.verify_any(
            data, self.issuer_certificates
        ):
            return make_response(
                request, 400, "El certificado no es valido", "text/plain"
            )
        self.token_counter += 1
        token = f"token-{self.token_counter}"
        now = fields.Datetime.now()
        self.tokens[token] = now + timedelta(hours=1)
        return make_response(
            request,
            200,
            {
                "token": token,
                "expira": (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "expedido": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )

    # ------------------------------------------------------------------
    # e-CF reception and status (R49-R52)
    # ------------------------------------------------------------------

    def _reception(self, request):
        assert "Content-Length" in request.headers, "R49: explicit Content-Length"
        assert "chunked" not in request.headers.get("Transfer-Encoding", "")
        filename, content_type, data = parse_multipart(request)["xml"]
        assert content_type == "text/xml"
        self.received.append((filename, data))
        if self.reception:
            answer = self.reception.popleft()
            return (
                make_response(request, *answer)
                if isinstance(answer, tuple)
                else (make_response(request, 200, answer))
            )
        self.track_counter += 1
        return make_response(request, 200, {"trackId": f"track-{self.track_counter}"})

    def _status(self, request):
        track_id = parse_qs(urlsplit(request.url).query).get("trackid", [""])[0]
        if self.status:
            answer = dict(self.status.popleft())
        else:
            answer = {"codigo": 1, "estado": "Aceptado", "mensajes": []}
        answer.setdefault("trackId", track_id)
        answer.setdefault("secuenciaUtilizada", True)
        answer.setdefault("fechaRecepcion", "15/06/2026 8:00:00 AM")
        return make_response(request, 200, answer)

    def _trackids(self, request):
        status, body = self.trackids or (200, [])
        return make_response(request, status, body)

    # ------------------------------------------------------------------
    # RFCE (R61)
    # ------------------------------------------------------------------

    def _rfce(self, request):
        filename, _content_type, data = parse_multipart(request)["xml"]
        self.received.append((filename, data))
        root = etree.fromstring(data)
        encf = root.findtext("Encabezado/IdDoc/eNCF")
        if self.rfce:
            return make_response(request, 200, self.rfce.popleft())
        return make_response(
            request,
            200,
            {
                "codigo": 1,
                "estado": "Aceptado",
                "mensajes": [],
                "encf": encf,
                "secuenciaUtilizada": True,
            },
        )

    def _rfce_query(self, request):
        status, body = self.rfce_query or (404, {"mensaje": "No encontrado"})
        return make_response(request, status, body)

    # ------------------------------------------------------------------
    # Directory and buyers (R63-R65)
    # ------------------------------------------------------------------

    def _directory(self, request):
        rnc = parse_qs(urlsplit(request.url).query).get("RNC", [""])[0]
        status, body = self.directory.get(rnc, (200, []))
        return make_response(request, status, body)

    def _buyer_seed(self, request):
        return self._seed(request)

    def _buyer_validate(self, request):
        _filename, _content_type, data = parse_multipart(request)["xml"]
        if not xmlsec_tools.verify_any(data, self.issuer_certificates):
            return make_response(request, 400, "Firma invalida", "text/plain")
        token = f"buyer-token-{len(self.buyer_tokens) + 1}"
        self.buyer_tokens.add(token)
        now = fields.Datetime.now()
        return make_response(
            request,
            200,
            {
                "token": token,
                "expira": (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "expedido": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )

    def _buyer_reception(self, request):
        if self.buyer_requires_auth:
            header = request.headers.get("Authorization", "")
            if header[7:] not in self.buyer_tokens:
                return make_response(request, 401, b"", "text/plain")
        filename, _content_type, data = parse_multipart(request)["xml"]
        self.buyer_received.append((filename, data))
        ecf = etree.fromstring(data)
        root = etree.Element("ARECF")
        detail = etree.SubElement(root, "DetalleAcusedeRecibo")
        for tag, text in (
            ("Version", "1.0"),
            ("RNCEmisor", ecf.findtext("Encabezado/Emisor/RNCEmisor")),
            ("RNCComprador", ecf.findtext("Encabezado/Comprador/RNCComprador")),
            ("eNCF", ecf.findtext("Encabezado/IdDoc/eNCF")),
            ("Estado", self.buyer_estado),
        ):
            etree.SubElement(detail, tag).text = text
        if self.buyer_estado == "1":
            etree.SubElement(detail, "CodigoMotivoNoRecibido").text = "3"
        etree.SubElement(detail, "FechaHoraAcuseRecibo").text = self.buyer_signed_at
        body = xmlsec_tools.sign(
            root, self.buyer_key, self.buyer_certificate, chain=self.buyer_chain
        )
        if self.buyer_broken_signature:
            body = body.replace(b"<Version>1.0</Version>", b"<Version>1.1</Version>")
        return make_response(request, 200, body, "text/xml")

    # ------------------------------------------------------------------
    # ANECF (R72, R73)
    # ------------------------------------------------------------------

    def _anecf(self, request):
        filename, _content_type, data = parse_multipart(request)["xml"]
        self.received.append((filename, data))
        status, body = self.anecf or (
            200,
            {
                "rnc": "131000001",
                "codigo": "1",
                "nombre": "Anulacion de rangos",
                "mensajes": ["Rangos anulados correctamente."],
            },
        )
        return make_response(request, status, body)
