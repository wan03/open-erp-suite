"""Inbound services (spec R4-R29).

The reception service is defined here. The seed, seed-validation and
commercial-approval services stay those of `l10n_do_ecf` (issuer R68-R70b, R19):
this controller only wraps them with the protections of section D (rate and size
limits, JSON error bodies, request log), and lets the seed validation answer XML
(R20). Their checks, including the issuer's R70a signer trust, are not repeated.
"""

import json
import logging

from lxml import etree
from werkzeug.exceptions import NotFound

from odoo import SUPERUSER_ID, api, http
from odoo.http import request

from odoo.addons.l10n_do_ecf.const import INBOUND_PATH_RECEPTION
from odoo.addons.l10n_do_ecf.controllers.main import (
    REFUSAL_REASON_KEY,
    EcfInboundController,
)

from ..const import SIZE_LIMITS
from ..tools import inbound

_logger = logging.getLogger(__name__)

XML_TYPES = ("application/xml", "text/xml")
XML_CONTENT_TYPE = "application/xml; charset=utf-8"


def _route(service, route=None, **routing):
    """R4, R25: every method reaches the endpoint (405 is answered by the
    module, R26), no session is saved, and the body limit is the service's."""
    return http.route(
        route,
        methods=None,
        csrf=False,
        save_session=False,
        max_content_length=SIZE_LIMITS[service],
        l10n_do_ecf_service=service,
        **routing,
    )


def _refusal_reason(response):
    return request.httprequest.environ.get(REFUSAL_REASON_KEY) or (
        response.get_data(as_text=True)[:200]
    )


class EcfReceiverController(EcfInboundController):
    # ------------------------------------------------------------------
    # Issuer services, wrapped (R19-R22)
    # ------------------------------------------------------------------

    @_route("seed")
    def ecf_seed(self, **kwargs):
        info = inbound.current()
        try:
            response = super().ecf_seed(**kwargs)
        except NotFound:
            return inbound.answer(info, 404, internal_reason="no inbound auth")
        if response.status_code == 429:
            # The issuer's own per-IP seed limit.
            return inbound.answer(
                info,
                429,
                headers=[("Retry-After", "60")],
                internal_reason="issuer seed limit",
            )
        return inbound.answer(
            info,
            response.status_code,
            body=response.get_data(),
            content_type=XML_CONTENT_TYPE,
        )

    @_route("validate")
    def ecf_validate_seed(self, **kwargs):
        info = inbound.current()
        try:
            response = super().ecf_validate_seed(**kwargs)
        except NotFound:
            return inbound.answer(info, 404, internal_reason="no inbound auth")
        if response.status_code != 200:
            return inbound.answer(
                info, 400, internal_reason=_refusal_reason(response)
            )
        values = json.loads(response.get_data())
        if self._wants_xml():
            return inbound.answer(
                info,
                200,
                body=self._authentication_xml(values),
                content_type=XML_CONTENT_TYPE,
            )
        return inbound.answer(
            info,
            200,
            body=json.dumps(values),
            content_type="application/json",
        )

    @_route("approval")
    def ecf_commercial_approval(self, **kwargs):
        info = inbound.current()
        response = super().ecf_commercial_approval(**kwargs)
        status = response.status_code
        if status == 401:
            return inbound.answer(
                info,
                401,
                headers=[("WWW-Authenticate", "Bearer")],
                internal_reason="missing, unknown or expired token",
            )
        if status != 200:
            return inbound.answer(
                info, 400, internal_reason=_refusal_reason(response)
            )
        return inbound.answer(info, 200, body=response.get_data())

    @staticmethod
    def _wants_xml():
        """R20: XML when the Accept header prefers it to JSON."""
        best = request.httprequest.accept_mimetypes.best_match(
            ["application/json", *XML_TYPES]
        )
        return best in XML_TYPES

    @staticmethod
    def _authentication_xml(values):
        """R20: the token as XML root RespuestaAutenticacion."""
        root = etree.Element("RespuestaAutenticacion")
        for tag in ("token", "expira", "expedido"):
            etree.SubElement(root, tag).text = str(values.get(tag) or "")
        return etree.tostring(root, xml_declaration=True, encoding="utf-8")

    # ------------------------------------------------------------------
    # Reception (R4-R18)
    # ------------------------------------------------------------------

    @_route("reception", INBOUND_PATH_RECEPTION, type="http", auth="public")
    def ecf_reception(self, **kwargs):
        info = inbound.current()
        data, problem = self._reception_upload()
        if problem:
            return inbound.answer(info, 400, internal_reason=problem)
        try:
            with request.env.registry.cursor() as cr:
                # R16: the record is committed before the answer goes out.
                env = api.Environment(cr, SUPERUSER_ID, {})
                result = env["l10n_do_ecf.received"]._receive_inbound(
                    data, info["client_ip"], self._token_check
                )
        except Exception:
            # R16, R26: storing or signing failed; the issuer will retry.
            _logger.exception("e-CF reception %s failed", info["reference"])
            return inbound.answer(info, 503, internal_reason="processing failed")
        headers = []
        if result["status"] == 401:
            headers.append(("WWW-Authenticate", "Bearer"))
        return inbound.answer(
            info,
            result["status"],
            body=result.get("body"),
            content_type=XML_CONTENT_TYPE,
            headers=headers,
            verdict=result.get("verdict"),
            reason_code=result.get("reason_code"),
            company_id=result.get("company_id"),
            encf=result.get("encf"),
            internal_reason=result.get("internal_reason"),
        )

    @staticmethod
    def _reception_upload():
        """R5: one non-empty file part named `xml` in a multipart body.

        :returns: (bytes, None) or (None, internal reason of the 400)."""
        httprequest = request.httprequest
        if httprequest.mimetype != "multipart/form-data":
            return None, f"not multipart ({httprequest.mimetype or 'no type'})"
        parts = httprequest.files.getlist("xml") + httprequest.form.getlist("xml")
        if len(parts) != 1:
            return None, f"{len(parts)} parts named xml"
        part = parts[0]
        if isinstance(part, str):
            return None, "the xml part is not a file"
        data = part.read()
        if not data:
            return None, "the xml part is empty"
        return data, None

    def _token_check(self, env, fingerprint):
        """R7, R20: the Bearer token is one the issuer's seed validation issued
        and has not expired (the issuer's own lookup), and, as issuer R70a ties
        tokens to certificates, it was obtained with the certificate that signed
        the document."""
        seed = self._token_seed(env)
        if not seed:
            return False
        return not seed.certificate_fingerprint or (
            seed.certificate_fingerprint == fingerprint
        )

    # ------------------------------------------------------------------
    # Anything else under /fe/ (R26)
    # ------------------------------------------------------------------

    @_route("other", "/fe/<path:subpath>", type="http", auth="public")
    def ecf_unknown_path(self, subpath=None, **kwargs):
        return inbound.answer(
            inbound.current(), 404, internal_reason=f"unknown path {subpath}"[:200]
        )
