"""Inbound services of the issuer (spec R68-R70): optional authentication and the
commercial-approval reception (ACECF)."""

import json
import logging
import secrets
from datetime import datetime, timedelta, timezone

from odoo import fields, http
from odoo.http import request

from ..const import INBOUND_PATH_APPROVAL, INBOUND_PATH_SEED, INBOUND_PATH_VALIDATE
from ..tools import xmldsig, xmltools

_logger = logging.getLogger(__name__)

SEED_VALIDITY = timedelta(minutes=5)  # R70 (our design)
TOKEN_VALIDITY = timedelta(hours=1)  # R70 (our design)
XSI = "http://www.w3.org/2001/XMLSchema-instance"
XSD = "http://www.w3.org/2001/XMLSchema"


def _text(status, message):
    return request.make_response(
        message, headers=[("Content-Type", "text/plain; charset=utf-8")], status=status
    )


def _uploaded_xml():
    upload = request.httprequest.files.get("xml")
    if upload is not None:
        return upload.read()
    return request.httprequest.get_data() or b""


class EcfInboundController(http.Controller):
    # ------------------------------------------------------------------
    # Authentication (R68, R70)
    # ------------------------------------------------------------------

    @http.route(
        INBOUND_PATH_SEED, type="http", auth="public", methods=["GET"], csrf=False
    )
    def ecf_seed(self, **kwargs):
        env = request.env(su=True)
        now = fields.Datetime.now()
        value = secrets.token_urlsafe(48)
        moment = now.replace(tzinfo=timezone.utc).isoformat()
        xml = (
            f'<?xml version="1.0" encoding="utf-8"?><SemillaModel xmlns:xsi="{XSI}" '
            f'xmlns:xsd="{XSD}"><valor>{value}</valor><fecha>{moment}</fecha>'
            "</SemillaModel>"
        )
        env["l10n_do_ecf.seed"].create({"value": value, "issued_at": now, "xml": xml})
        return request.make_response(
            xml, headers=[("Content-Type", "application/xml; charset=utf-8")]
        )

    @http.route(
        INBOUND_PATH_VALIDATE, type="http", auth="public", methods=["POST"], csrf=False
    )
    def ecf_validate_seed(self, **kwargs):
        env = request.env(su=True)
        data = _uploaded_xml()
        try:
            root, _certificate = xmldsig.verify(data)
        except xmldsig.SignatureError as error:
            return _text(400, f"Invalid signature: {error}")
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
            return _text(400, "Unknown, expired or altered seed.")
        token = secrets.token_urlsafe(48)
        expires = now + TOKEN_VALIDITY
        seed.write({"used": True, "token": token, "token_expires_at": expires})
        body = {
            "token": token,
            "expira": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expedido": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        return request.make_response(
            json.dumps(body), headers=[("Content-Type", "application/json")]
        )

    # ------------------------------------------------------------------
    # Commercial approval (R69)
    # ------------------------------------------------------------------

    # TODO: tokens are valid for every company of the database (question 7 on
    # issue #6).
    def _token_is_valid(self, env):
        header = request.httprequest.headers.get("Authorization", "")
        if not header.lower().startswith("bearer "):
            return False
        token = header[7:].strip()
        seed = env["l10n_do_ecf.seed"].search([("token", "=", token)], limit=1)
        return bool(seed and seed.token_expires_at > fields.Datetime.now())

    @http.route(
        INBOUND_PATH_APPROVAL, type="http", auth="public", methods=["POST"], csrf=False
    )
    def ecf_commercial_approval(self, **kwargs):
        env = request.env(su=True)
        data = _uploaded_xml()
        try:
            root = xmltools.parse(data)
        except Exception:  # pylint: disable=broad-except
            return _text(400, "The XML cannot be parsed.")
        detail = root.find("DetalleAprobacionComercial")
        values = {}
        if detail is not None:
            values = {child.tag: (child.text or "").strip() for child in detail}
        rnc = values.get("RNCEmisor", "")
        companies = env["res.company"].search([("l10n_do_ecf_enabled", "=", True)])
        company = companies.filtered(lambda c: c._l10n_do_ecf_rnc() == rnc)[:1]
        if company.l10n_do_ecf_inbound_auth and not self._token_is_valid(env):
            return _text(401, "Authentication required.")
        error = self._check_acecf(env, root, data, values, company)
        if isinstance(error, str):
            return _text(400, error)
        error._apply_acecf(data, values)
        return _text(200, "OK")

    def _check_acecf(self, env, root, data, values, company):
        """R69: return the e-CF document, or a short reason for HTTP 400."""
        if root.tag != "ACECF":
            return "The root element must be ACECF."
        errors = xmltools.validate(root, "ACECF")
        if errors:
            return "The ACECF does not match DGII's schema: " + errors[0]
        try:
            xmldsig.verify(data)
        except xmldsig.SignatureError as error:
            return f"Invalid signature: {error}"
        if not company:
            return "RNCEmisor is not an issuer of this service."
        document = env["l10n_do_ecf.document"].search(
            [("company_id", "=", company.id), ("encf", "=", values.get("eNCF"))],
            order="id desc",
            limit=1,
        )
        if not document:
            return "Unknown e-NCF."
        if document.state not in ("accepted", "accepted_conditional"):
            return "The e-CF is not accepted by DGII."
        try:
            issue_date = datetime.strptime(
                values.get("FechaEmision", ""), "%d-%m-%Y"
            ).date()
            total = float(values.get("MontoTotal", ""))
        except ValueError:
            return "FechaEmision or MontoTotal is malformed."
        if values.get("RNCComprador") != (document.buyer_rnc or ""):
            return "RNCComprador does not match the e-CF."
        if issue_date != document.issue_date:
            return "FechaEmision does not match the e-CF."
        if abs(total - float(document.total_text or 0)) > 0.001:
            return "MontoTotal does not match the e-CF."
        if values.get("Estado") not in ("1", "2"):
            return "Estado must be 1 or 2."
        return document
