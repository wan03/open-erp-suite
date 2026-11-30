"""Inbound services of the issuer (spec R68-R70b): optional authentication and the
commercial-approval reception (ACECF).

R70b: callers learn nothing from a refusal. Every refusal of an ACECF is the same
HTTP 400 with the same text; the reason is only logged. Parser, signature and XSD
error texts are never sent back.
"""

import json
import logging
import secrets
from datetime import datetime, timedelta, timezone

from odoo import fields, http
from odoo.http import request

from ..const import (
    INBOUND_PATH_APPROVAL,
    INBOUND_PATH_SEED,
    INBOUND_PATH_VALIDATE,
    INBOUND_SEED_MINUTES,
    MAX_INBOUND_BYTES,
)
from ..tools import xmldsig, xmltools

_logger = logging.getLogger(__name__)

SEED_VALIDITY = timedelta(minutes=INBOUND_SEED_MINUTES)  # R70 (our design)
TOKEN_VALIDITY = timedelta(hours=1)  # R70 (our design)
SEEDS_PER_IP_PER_MINUTE = 10  # issue #11 (our design)
REFUSED = "documento no aceptado"  # R70b: the only text a refusal carries
REFUSAL_REASON_KEY = "l10n_do_ecf.refusal_reason"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
XSD = "http://www.w3.org/2001/XMLSchema"


def _text(status, message):
    return request.make_response(
        message, headers=[("Content-Type", "text/plain; charset=utf-8")], status=status
    )


def _refuse(reason):
    """R70b: log the reason, answer the fixed text."""
    _logger.info("Inbound e-CF document refused: %s", reason)
    # Kept on the request for an inbound request log (l10n_do_ecf_receiver R29).
    request.httprequest.environ[REFUSAL_REASON_KEY] = reason
    return _text(400, REFUSED)


def _uploaded_xml():
    """The uploaded XML, or None when it is larger than MAX_INBOUND_BYTES.

    The routes also set `max_content_length`, so the server refuses larger bodies
    (HTTP 413) before parsing the multipart form; this check covers the rest."""
    upload = request.httprequest.files.get("xml")
    if upload is not None:
        data = upload.read(MAX_INBOUND_BYTES + 1)
    else:
        data = request.httprequest.get_data() or b""
    if len(data) > MAX_INBOUND_BYTES:
        return None
    return data


def _inbound_auth_companies(env):
    return env["res.company"].search(
        [("l10n_do_ecf_enabled", "=", True), ("l10n_do_ecf_inbound_auth", "=", True)]
    )


class EcfInboundController(http.Controller):
    # ------------------------------------------------------------------
    # Authentication (R68, R70)
    # ------------------------------------------------------------------

    @http.route(
        INBOUND_PATH_SEED, type="http", auth="public", methods=["GET"], csrf=False
    )
    def ecf_seed(self, **kwargs):
        env = request.env(su=True)
        if not _inbound_auth_companies(env):
            # Issue #11: no company offers inbound authentication.
            raise request.not_found()
        now = fields.Datetime.now()
        client_ip = request.httprequest.remote_addr or ""
        Seed = env["l10n_do_ecf.seed"]
        recent = Seed.search_count(
            [
                ("client_ip", "=", client_ip),
                ("issued_at", ">", now - timedelta(minutes=1)),
            ]
        )
        if recent >= SEEDS_PER_IP_PER_MINUTE:
            return _text(429, "Too many requests")
        value = secrets.token_urlsafe(48)
        moment = now.replace(tzinfo=timezone.utc).isoformat()
        xml = (
            f'<?xml version="1.0" encoding="utf-8"?><SemillaModel xmlns:xsi="{XSI}" '
            f'xmlns:xsd="{XSD}"><valor>{value}</valor><fecha>{moment}</fecha>'
            "</SemillaModel>"
        )
        Seed.create(
            {"value": value, "issued_at": now, "xml": xml, "client_ip": client_ip}
        )
        return request.make_response(
            xml, headers=[("Content-Type", "application/xml; charset=utf-8")]
        )

    @http.route(
        INBOUND_PATH_VALIDATE,
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        max_content_length=MAX_INBOUND_BYTES,
    )
    def ecf_validate_seed(self, **kwargs):
        env = request.env(su=True)
        if not _inbound_auth_companies(env):
            raise request.not_found()
        data = _uploaded_xml()
        if data is None:
            return _refuse(f"seed larger than {MAX_INBOUND_BYTES} bytes")
        try:
            root, certificate = xmldsig.verify(data)
        except xmldsig.SignatureError as error:
            return _refuse(f"seed signature: {error}")
        value = (root.findtext("valor") or "").strip()
        moment = (root.findtext("fecha") or "").strip()
        now = fields.Datetime.now()
        seed = env["l10n_do_ecf.seed"].search(
            [("value", "=", value), ("used", "=", False), ("token", "=", False)],
            limit=1,
        )
        if (
            root.tag != "SemillaModel"
            or not seed
            or now - seed.issued_at > SEED_VALIDITY
            or xmltools.parse(seed.xml.encode()).findtext("fecha") != moment
        ):
            return _refuse("unknown, used, expired or altered seed")
        token = secrets.token_urlsafe(48)
        expires = now + TOKEN_VALIDITY
        # R70a: the token is tied to the certificate that signed the seed.
        seed.write(
            {
                "used": True,
                "token": token,
                "token_expires_at": expires,
                "certificate_fingerprint": xmldsig.certificate_fingerprint(certificate),
            }
        )
        body = {
            "token": token,
            "expira": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expedido": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        return request.make_response(
            json.dumps(body), headers=[("Content-Type", "application/json")]
        )

    # ------------------------------------------------------------------
    # Commercial approval (R69, R70a, R70b)
    # ------------------------------------------------------------------

    # TODO: tokens are valid for every company of the database (question 7 on
    # issue #6).
    def _token_seed(self, env):
        """The seed record of a valid Bearer token, or an empty recordset."""
        header = request.httprequest.headers.get("Authorization", "")
        if not header.lower().startswith("bearer "):
            return env["l10n_do_ecf.seed"]
        token = header[7:].strip()
        if not token:
            return env["l10n_do_ecf.seed"]
        seed = env["l10n_do_ecf.seed"].search([("token", "=", token)], limit=1)
        if not seed or seed.token_expires_at <= fields.Datetime.now():
            return env["l10n_do_ecf.seed"]
        return seed

    @http.route(
        INBOUND_PATH_APPROVAL,
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        max_content_length=MAX_INBOUND_BYTES,
    )
    def ecf_commercial_approval(self, **kwargs):
        # R70a.4: the receipt time of an ACECF is the arrival of the POST.
        received_at = fields.Datetime.now()
        env = request.env(su=True)
        data = _uploaded_xml()
        if data is None:
            return _refuse(f"ACECF larger than {MAX_INBOUND_BYTES} bytes")
        try:
            root = xmltools.parse(data)
        except Exception as error:
            return _refuse(f"ACECF cannot be parsed: {error}")
        detail = root.find("DetalleAprobacionComercial")
        values = {}
        if detail is not None:
            values = {child.tag: (child.text or "").strip() for child in detail}
        rnc = values.get("RNCEmisor", "")
        companies = env["res.company"].search([("l10n_do_ecf_enabled", "=", True)])
        company = companies.filtered(lambda c: c._l10n_do_ecf_rnc() == rnc)[:1]
        token_seed = env["l10n_do_ecf.seed"]
        if company.l10n_do_ecf_inbound_auth:
            token_seed = self._token_seed(env)
            if not token_seed:
                return _text(401, "Authentication required.")
        try:
            result = self._check_acecf(env, root, data, values, company)
        except Exception as error:
            # R70b: whatever fails while checking is a refusal, never a 500.
            result = f"check failed: {type(error).__name__}"
        if isinstance(result, str):
            return _refuse(f"{result} (e-NCF {values.get('eNCF')})")
        document, certificate = result
        if token_seed and token_seed.certificate_fingerprint != (
            xmldsig.certificate_fingerprint(certificate)
        ):
            # R70a: a token only posts documents signed by its own certificate.
            return _refuse(
                "signed by another certificate than the token's "
                f"(e-NCF {values.get('eNCF')})"
            )
        document._receive_acecf(data, values, certificate, received_at=received_at)
        return _text(200, "OK")

    def _check_acecf(self, env, root, data, values, company):
        """R69: return (e-CF document, signing certificate), or the reason of the
        refusal (logged only, R70b)."""
        if root.tag != "ACECF":
            return "the root element is not ACECF"
        errors = xmltools.validate(root, "ACECF")
        if errors:
            return "XSD: " + errors[0]
        try:
            _root, certificate = xmldsig.verify(data)
        except xmldsig.SignatureError as error:
            return f"signature: {error}"
        if not company:
            return "RNCEmisor is not an issuer of this service"
        document = env["l10n_do_ecf.document"].search(
            [("company_id", "=", company.id), ("encf", "=", values.get("eNCF"))],
            order="id desc",
            limit=1,
        )
        if not document:
            return "unknown e-NCF"
        if document.state not in ("accepted", "accepted_conditional"):
            return "the e-CF is not accepted by DGII"
        try:
            issue_date = datetime.strptime(
                values.get("FechaEmision", ""), "%d-%m-%Y"
            ).date()
            total = float(values.get("MontoTotal", ""))
        except ValueError:
            return "FechaEmision or MontoTotal is malformed"
        if values.get("RNCComprador") != (document.buyer_rnc or ""):
            return "RNCComprador does not match"
        if issue_date != document.issue_date:
            return "FechaEmision does not match"
        if abs(total - float(document.total_text or 0)) > 0.001:
            return "MontoTotal does not match"
        if values.get("Estado") not in ("1", "2"):
            return "Estado is not 1 or 2"
        return document, certificate
