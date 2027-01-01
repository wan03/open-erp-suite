# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Signer routes of sign_oca, hardened (specs/sign_oca_workflow.md section K).

Every signer route checks the token itself, in constant time, even for logged-in
users (R97): only the signer's own user may act without it. Unknown ids, wrong
tokens and replaced signers get the same 404 page (R94, R96); failed checks are
counted per address (R95). Statuses and the R100 headers are applied after the
route ran (ir.http), so that what the route recorded is committed.
"""

import base64

from odoo import http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request
from odoo.tools import consteq

from odoo.addons.sign_oca.controllers.main import PortalSign

from ..models.evidence_format import sha256_hex
from ..models.internal import as_signer

MARK = "X-Sign-Workflow"
STATUS = "X-Sign-Workflow-Status"


def client_address():
    route = request.httprequest.access_route
    return (route[-1] if route else request.httprequest.remote_addr) or ""


def mark_response(status=None):
    """Ask ir.http to apply the R100 headers, and a status, to the response."""
    request.future_response.headers[MARK] = "1"
    if status:
        request.future_response.headers[STATUS] = str(status)


class SignWorkflowPortal(PortalSign):
    # Checks --------------------------------------------------------------------------
    def _sign_workflow_lang(self, company=None):
        company = company or request.env.company
        lang = company.sudo()._sign_workflow_lang()
        request.update_context(lang=lang)
        return lang

    def _sign_workflow_signer(self, signer_id, access_token):
        """R94-R97: the signer (sudo) or the error status (404 or 429)."""
        Throttle = request.env["sign.oca.workflow.throttle"].sudo()
        address = client_address()
        if Throttle._is_blocked("token", address):
            return None, 429
        signer = request.env["sign.oca.request.signer"].sudo().browse(signer_id)
        signer = signer.exists()
        valid = False
        if signer and signer.workflow_state != "replaced":
            user = request.env.user
            if not user._is_public() and user.partner_id == signer.partner_id:
                valid = True
            elif (
                access_token
                and signer.access_token
                and consteq(signer.access_token, access_token)
            ):
                valid = True
        if not valid:
            Throttle._hit("token", address)
            return None, 404
        return signer, None

    def _sign_workflow_session_digest(self):
        sid = request.session.sid or ""
        return sha256_hex(sid[:42].encode()) if sid else False

    def _sign_workflow_acting(self, signer):
        """The signer marked as checked by this request (R97), with the digest of
        this browser session (R44). The session is kept, so that a code verified
        here stays bound to this browser."""
        request.session.touch()
        return as_signer(signer, self._sign_workflow_session_digest())

    # Responses ------------------------------------------------------------------------
    def _sign_workflow_message_page(self, title, message, status=200, company=None):
        company = company or request.env.company
        mark_response(status if status != 200 else None)
        return request.render(
            "sign_oca_workflow.portal_message",
            {
                "title": title,
                "message": message,
                "company": company,
                "lang": request.env.lang,
            },
            status=status,
        )

    def _sign_workflow_error_page(self, status):
        self._sign_workflow_lang()
        env = request.env
        if status == 429:
            return self._sign_workflow_message_page(
                env._("Too many attempts"),
                env._("Too many attempts. Try again later."),
                status=429,
            )
        return self._sign_workflow_message_page(
            env._("Link not valid"),
            env._(
                "This link is not valid. Check that you copied the whole link from "
                "the e-mail."
            ),
            status=404,
        )

    def _sign_workflow_json_error(self, status):
        self._sign_workflow_lang()
        env = request.env
        mark_response(status)
        if status == 429:
            return {"error": env._("Too many attempts. Try again later.")}
        return {
            "error": env._(
                "This link is not valid. Check that you copied the whole link from "
                "the e-mail."
            )
        }

    # sign_oca's routes ----------------------------------------------------------------
    @http.route()
    def get_sign_oca_access(self, signer_id, access_token, **kwargs):
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_error_page(status)
        mark_response()
        sign_request = signer.request_id
        if not sign_request.workflow_enabled:
            return super().get_sign_oca_access(signer_id, signer.access_token, **kwargs)
        self._sign_workflow_lang(sign_request.company_id)
        state_page = self._sign_workflow_state_page(signer)
        if state_page is not None:
            return state_page
        return self._sign_workflow_document_page(signer)

    def _sign_workflow_document_page(self, signer):
        """sign_oca's signing page, in the signers' language (R146)."""
        signer._sign_workflow_on_page_open()
        return request.render(
            "sign_oca.portal_sign_document",
            {
                "doc": signer.request_id,
                "partner": signer.partner_id,
                "signer": signer,
                "access_token": signer.access_token,
                "sign_oca_backend_info": {
                    "access_token": signer.access_token,
                    "signer_id": signer.id,
                    "lang": request.env.lang,
                },
            },
        )

    def _sign_workflow_state_page(self, signer):
        """R19, R103: the page shown instead of the document, or None."""
        env = request.env
        sign_request = signer.request_id
        company = sign_request.company_id
        if signer.workflow_state == "waiting" and sign_request.state == "0_sent":
            if not sign_request._sign_workflow_is_past_expiry():
                return self._sign_workflow_message_page(
                    env._("Not your turn yet"),
                    signer._sign_workflow_turn_message(),
                    company=company,
                )
        if sign_request._sign_workflow_can_act() and signer.workflow_state == "invited":
            return None
        if (
            sign_request.state == "2_signed"
            and sign_request._sign_workflow_downloads_open()
        ):
            # R92: the signed document and the certificate, for a while.
            mark_response()
            return request.render(
                "sign_oca_workflow.portal_completed",
                {
                    "title": env._("Signed document"),
                    "message": signer._sign_workflow_state_message(),
                    "company": company,
                    "lang": request.env.lang,
                    "downloads": [
                        (
                            env._("Download the signed document"),
                            self._sign_workflow_download_url(signer, "document"),
                        ),
                        (
                            env._("Download the certificate"),
                            self._sign_workflow_download_url(signer, "certificate"),
                        ),
                    ],
                },
            )
        return self._sign_workflow_message_page(
            env._("Signature request"),
            signer._sign_workflow_state_message(),
            company=company,
        )

    @http.route()
    def get_sign_oca_content_access(self, signer_id, access_token):
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_error_page(status)
        mark_response()
        sign_request = signer.request_id
        if not sign_request.workflow_enabled:
            return super().get_sign_oca_content_access(signer_id, signer.access_token)
        if not (
            sign_request._sign_workflow_can_act() and signer.workflow_state == "invited"
        ):
            # R19: not the signer's turn, or nothing left to sign.
            return request.make_response(
                "", headers=[("Content-Type", "text/plain")], status=403
            )
        raw = base64.b64decode(sign_request.data)
        signer._sign_workflow_viewed(sha256_hex(raw))
        return request.make_response(raw, headers=[("Content-Type", "application/pdf")])

    @http.route()
    def get_sign_oca_info_access(self, signer_id, access_token):
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_json_error(status)
        mark_response()
        if not signer.request_id.workflow_enabled:
            return signer.get_info(access_token=access_token)
        self._sign_workflow_lang(signer.request_id.company_id)
        return self._sign_workflow_acting(signer).get_info(access_token=access_token)

    @http.route()
    def get_sign_oca_sign_access(
        self, signer_id, access_token, items, latitude=False, longitude=False
    ):
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_json_error(status)
        mark_response()
        sign_request = signer.request_id
        if sign_request.workflow_enabled:
            self._sign_workflow_lang(sign_request.company_id)
        acting = self._sign_workflow_acting(signer)
        # R51, R56: refusals are answered as data; an integrity failure is
        # recorded outside the savepoint so that it stays.
        error = acting._sign_workflow_sign_gate()
        if error:
            return {"error": error}
        try:
            with request.env.cr.savepoint():
                return acting.action_sign(
                    items,
                    access_token=access_token,
                    latitude=latitude,
                    longitude=longitude,
                )
        except UserError as exc:
            return {"error": str(exc)}

    # The workflow's own steps (R33, R39, R43, R61) -----------------------------------
    def _sign_workflow_step(self, signer_id, access_token, action):
        """Run one step of the signer page; refusals are answered as data, so that
        what the step recorded (failed attempts, events) is kept."""
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_json_error(status)
        mark_response()
        sign_request = signer.request_id
        self._sign_workflow_lang(sign_request.company_id)
        if not sign_request.workflow_enabled:
            return {"error": signer._sign_workflow_closed_message()}
        return action(self._sign_workflow_acting(signer))

    @http.route(
        "/sign_oca_workflow/consent/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_consent(self, signer_id, access_token):
        return self._sign_workflow_step(
            signer_id, access_token, lambda s: s._sign_workflow_accept_consent()
        )

    @http.route(
        "/sign_oca_workflow/code/send/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_code_send(self, signer_id, access_token):
        return self._sign_workflow_step(
            signer_id, access_token, lambda s: s._sign_workflow_send_code()
        )

    @http.route(
        "/sign_oca_workflow/code/verify/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_code_verify(self, signer_id, access_token, code=""):
        return self._sign_workflow_step(
            signer_id, access_token, lambda s: s._sign_workflow_verify_code(code)
        )

    @http.route(
        "/sign_oca_workflow/refuse/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_refuse(self, signer_id, access_token, reason=""):
        def refuse(acting):
            try:
                with request.env.cr.savepoint():
                    message = acting.action_sign_workflow_refuse(reason)
            except UserError as exc:
                return {"error": str(exc)}
            return {"ok": True, "message": message}

        return self._sign_workflow_step(signer_id, access_token, refuse)

    # Downloads after completion (R92) ------------------------------------------------
    def _sign_workflow_download_url(self, signer, kind):
        return f"/sign_oca_workflow/download/{signer.id}/{signer.access_token}/{kind}"

    @http.route(
        "/sign_oca_workflow/download/<int:signer_id>/<string:access_token>"
        "/<any(document,certificate):kind>",
        type="http",
        auth="public",
        methods=["GET"],
    )
    def sign_workflow_download(self, signer_id, access_token, kind):
        signer, status = self._sign_workflow_signer(signer_id, access_token)
        if status:
            return self._sign_workflow_error_page(status)
        sign_request = signer.request_id
        company = sign_request.company_id
        self._sign_workflow_lang(company)
        env = request.env
        if not (
            sign_request.workflow_enabled
            and sign_request._sign_workflow_downloads_open()
        ):
            return self._sign_workflow_message_page(
                env._("Signed document"),
                signer._sign_workflow_state_message(),
                status=403,
                company=company,
            )
        if kind == "document":
            raw = sign_request._sign_workflow_data_raw()
            filename = sign_request._sign_workflow_final_filename()
        else:
            attachment = (
                request.env["ir.attachment"]
                .sudo()
                .search(
                    [("res_model", "=", signer._name), ("res_id", "=", signer.id)],
                    order="id desc",
                    limit=1,
                )
            )
            raw, filename = attachment.raw, attachment.name
        if not raw:
            return self._sign_workflow_error_page(404)
        sign_request._sign_workflow_event(
            "downloaded", signer=signer, actor="signer", data={"file": kind}
        )
        mark_response()
        return request.make_response(
            raw,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", content_disposition(filename)),
            ],
        )

    # Public check page (R82, R83) ----------------------------------------------------
    def _sign_workflow_check_company(self):
        return request.env.ref("base.main_company").sudo()

    @http.route("/verificar-firma", type="http", auth="public", methods=["GET"])
    def sign_workflow_check_page(self, **kwargs):
        company = self._sign_workflow_check_company()
        self._sign_workflow_lang(company)
        env = request.env
        mark_response()
        return request.render(
            "sign_oca_workflow.check_page",
            {
                "title": env._("Check a signed document"),
                "message": env._(
                    "Enter the verification code printed on the certificate, or "
                    "choose the signed PDF: its fingerprint is computed in your "
                    "browser and only the fingerprint is sent."
                ),
                "company": company,
                "lang": request.env.lang,
            },
        )

    @http.route("/verificar-firma/consulta", type="jsonrpc", auth="public")
    def sign_workflow_check(self, code="", sha256="", **kwargs):
        company = self._sign_workflow_check_company()
        self._sign_workflow_lang(company)
        env = request.env
        Throttle = env["sign.oca.workflow.throttle"].sudo()
        address = client_address()
        if Throttle._is_blocked("check", address):
            mark_response(429)
            return {
                "found": False,
                "message": env._("Too many lookups. Wait a minute."),
            }
        Throttle._hit("check", address)
        mark_response()
        return env["sign.oca.request"]._sign_workflow_check_lookup(
            code=code, fingerprint=sha256
        )
