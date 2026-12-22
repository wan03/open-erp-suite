import base64
import json
import logging
import time
from collections import namedtuple
from datetime import datetime, timedelta, timezone

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from ..const import (
    ACCEPTED_STATES,
    APPROVAL_STATES,
    DEDUCTION_MODES,
    DELIVERED_TYPES,
    DELIVERY_STATES,
    DO_TZ,
    ECF_STATES,
    ENVIRONMENTS,
    FINAL_STATES,
    INBOUND_PATH_RECEPTION,
    MODIFICATION_CODES,
    PURCHASE_TYPES,
    STATUS_BACKOFF_MINUTES,
    STATUS_STOP_HOURS,
)
from ..tools import pki, xmldsig, xmltools
from .l10n_do_ecf_client import DgiiError, extract_message, parse_messages

_logger = logging.getLogger(__name__)

STATUS_CODES = {
    0: "not_found",
    1: "accepted",
    2: "rejected",
    3: "in_process",
    4: "accepted_conditional",
}
RFCE_STATES = {
    "aceptado": "accepted",
    "aceptado condicional": "accepted_conditional",
    "rechazado": "rejected",
}
TRACK_PREFERENCE = {
    "accepted": 0,
    "accepted_conditional": 1,
    "in_process": 2,
    "rejected": 3,
}
TRACK_ESTADOS = {
    "aceptado": "accepted",
    "aceptado condicional": "accepted_conditional",
    "en proceso": "in_process",
    "rechazado": "rejected",
}
DELIVERY_MAX_HOURS = 72
# R70a and specs/l10n_do_ecf_revocation.md: who signed a buyer response.
# trusted: whether the response changes the e-CF now; branch: "pin", "chain" or
# None (R70a.1); path: the certification path, if any; results: one revocation
# result per checked certificate (RV13); created: revocation sources created
# (RV5.2); held: the results that hold the response (RV1, RV3).
SignerOutcome = namedtuple("SignerOutcome", "trusted branch path results created held")


def backoff_minutes(attempt):
    """R51: 1, 2, 4, 8, 16, 32 minutes, then every 60 minutes."""
    if attempt < len(STATUS_BACKOFF_MINUTES):
        return STATUS_BACKOFF_MINUTES[attempt]
    return 60


class L10nDoEcfDocument(models.Model):
    _name = "l10n_do_ecf.document"
    _description = "e-CF document"
    _order = "id desc"
    _check_company_auto = True

    move_id = fields.Many2one(
        "account.move", required=True, readonly=True, index=True, ondelete="restrict"
    )
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    environment = fields.Selection(ENVIRONMENTS, required=True, readonly=True)
    document_type_id = fields.Many2one("l10n_latam.document.type", readonly=True)
    ecf_type = fields.Char(readonly=True)
    encf = fields.Char(string="e-NCF", required=True, readonly=True, index=True)
    range_id = fields.Many2one("l10n_do_ecf.range", readonly=True)
    state = fields.Selection(
        ECF_STATES, required=True, default="to_send", readonly=True
    )
    xml_attachment_id = fields.Many2one(
        "ir.attachment", string="Signed XML", readonly=True
    )
    filename = fields.Char(readonly=True)
    signed_at = fields.Datetime(string="Signature time", readonly=True)
    signed_at_local = fields.Char(
        string="Signature time (DGII)",
        readonly=True,
        help="FechaHoraFirma as written in the XML (Dominican local time).",
    )
    security_code = fields.Char(readonly=True)
    total_text = fields.Char(string="MontoTotal", readonly=True)
    buyer_rnc = fields.Char(readonly=True)
    # R129, R75: per note, the modified NCF, the code and the base type (R115).
    modified_ncf = fields.Char(string="Modified NCF", readonly=True)
    modification_code = fields.Selection(
        MODIFICATION_CODES, string="Modification code", readonly=True
    )
    base_type = fields.Char(
        readonly=True,
        help="For a credit or debit note: the type of the document it modifies, "
        "or that document's own base type when it is a debit note.",
    )
    issue_date = fields.Date(readonly=True)
    # R75, R142: how the move's down-payment deductions were written; empty when
    # it has none.
    deduction_mode = fields.Selection(
        DEDUCTION_MODES,
        string="Down-payment deductions",
        readonly=True,
        help="How this e-CF wrote the down payments its move deducts. Notes on the "
        "move write theirs the same way.",
    )
    track_id = fields.Char(string="TrackId", readonly=True, index=True)
    sent_at = fields.Datetime(readonly=True)
    last_check_at = fields.Datetime(readonly=True)
    next_check_at = fields.Datetime(readonly=True, index=True)
    retry_count = fields.Integer(readonly=True)
    check_count = fields.Integer(readonly=True)
    failure_kind = fields.Selection(
        [
            ("unreachable", "Unreachable"),
            ("timeout", "No answer (outcome unknown)"),
            ("auth", "Auth"),
            ("error", "Error"),
        ],
        readonly=True,
    )
    needs_review = fields.Boolean(readonly=True)
    is_contingency = fields.Boolean(string="Issued in contingency", readonly=True)
    is_replacement = fields.Boolean(
        string="Replaces a contingency NCF", readonly=True, help="R99"
    )
    dgii_code = fields.Char(readonly=True)
    dgii_messages = fields.Text(readonly=True)
    received_at_dgii = fields.Char(readonly=True)
    sequence_used = fields.Boolean(string="Sequence used (DGII)", readonly=True)
    is_rfce = fields.Boolean(string="Sent as RFCE", readonly=True)
    rfce_attachment_id = fields.Many2one("ir.attachment", readonly=True)
    delivery_state = fields.Selection(DELIVERY_STATES, readonly=True)
    delivery_reason = fields.Char(readonly=True)
    delivery_count = fields.Integer(readonly=True)
    delivery_next_at = fields.Datetime(readonly=True)
    arecf_attachment_id = fields.Many2one("ir.attachment", readonly=True)
    approval_state = fields.Selection(APPROVAL_STATES, readonly=True)
    approval_reason = fields.Char(readonly=True)
    acecf_attachment_id = fields.Many2one("ir.attachment", readonly=True)
    exchange_ids = fields.One2many("l10n_do_ecf.exchange", "document_id", readonly=True)
    response_ids = fields.One2many(
        "l10n_do_ecf.response", "document_id", string="Responses to review"
    )

    @api.depends("encf", "state")
    def _compute_display_name(self):
        labels = dict(self._fields["state"]._description_selection(self.env))
        for document in self:
            document.display_name = (
                f"{document.encf} ({labels.get(document.state, '')})"
            )

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R76: e-CF documents and their files are kept."""
        raise UserError(
            self.env._("e-CF documents are kept for ten years and cannot be deleted.")
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _client(self):
        return self.env["l10n_do_ecf.client"]

    def _xml_bytes(self):
        self.ensure_one()
        return base64.b64decode(self.xml_attachment_id.sudo().datas)

    def _attach(self, name, data, field):
        self.ensure_one()
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": name,
                    "raw": data,
                    "mimetype": "application/xml",
                    "res_model": self._name,
                    "res_id": self.id,
                    "company_id": self.company_id.id,
                }
            )
        )
        self.sudo()[field] = attachment
        return attachment

    def _log_exchange(self, operation, url, status=None, body=None, error=None):
        self.ensure_one()
        if isinstance(body, bytes):
            body = body.decode("utf-8", "replace")
        self.env["l10n_do_ecf.exchange"].sudo().create(
            {
                "document_id": self.id,
                "operation": operation,
                "url": url,
                "status_code": status,
                "body": body,
                "error": error,
            }
        )

    def _set_state(self, state, message=None):
        """R57: one chatter line per state change, on the move."""
        self.ensure_one()
        if state == self.state and not message:
            return
        old = self.state
        self.sudo().state = state
        labels = dict(self._fields["state"]._description_selection(self.env))
        body = self.env._(
            "e-CF %(encf)s: %(old)s → %(new)s",
            encf=self.encf,
            old=labels.get(old),
            new=labels.get(state),
        )
        if message:
            body = Markup("%s<br/>%s") % (body, message)
        self.move_id._message_log(body=body)

    def _flag_review(self, reason):
        self.ensure_one()
        if not self.needs_review:
            self.sudo().needs_review = True
            self.move_id.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.env._("e-CF needs review"),
                note=reason,
                user_id=self.company_id._l10n_do_ecf_manager().id,
            )

    def _url(self, path):
        return self.company_id._l10n_do_ecf_dgii_url(path, environment=self.environment)

    def _fc_url(self, path):
        return self.company_id._l10n_do_ecf_fc_url(path, environment=self.environment)

    # ------------------------------------------------------------------
    # Transactions around sending (issue #11 §3)
    # ------------------------------------------------------------------

    def _send_after_commit(self, interactive=True):
        """R95 and issue #11 §3: send once the current transaction has committed.

        Posting commits the e-NCF, the signed XML and the document (to_send)
        before any network call, so a rollback can never follow a send that DGII
        received, and the range's row lock is not held during HTTP calls. Each
        document is then sent in a transaction of its own.
        """
        if not self:
            return
        document_ids = tuple(self.ids)
        registry = self.env.registry
        uid, context = self.env.uid, dict(self.env.context)
        model = self._name

        def send():
            for document_id in document_ids:
                try:
                    with registry.cursor() as cr:
                        env = api.Environment(cr, uid, context)
                        env[model].browse(document_id).exists()._send_isolated(
                            interactive=interactive
                        )
                except Exception:
                    # The posting is committed; the cron retries what is left.
                    _logger.exception("e-CF document %s: sending failed", document_id)

        send.l10n_do_ecf_send = True  # lets the tests find this callback
        self.env.cr.postcommit.add(send)

    def _try_lock(self, states=None):
        """Lock the row of the document, or return False when another transaction
        holds it or its state is no longer one of `states`. The cron and a
        post-commit send must never process the same document at once (a second
        send of an e-NCF is a new, rejected TrackId at DGII, R52)."""
        self.ensure_one()
        self.flush_recordset()
        query = SQL("SELECT id FROM l10n_do_ecf_document WHERE id = %s", self.id)
        if states:
            query = SQL("%s AND state IN %s", query, tuple(states))
        self.env.cr.execute(SQL("%s FOR UPDATE SKIP LOCKED", query))
        if not self.env.cr.fetchone():
            return False
        self.invalidate_recordset()
        return True

    def _each_isolated(self, method, states=None, **kwargs):
        """Run `method` on each document, locked and in a savepoint of its own, so
        that one failing document never undoes the others (issue #11 §3). In a
        cron run, commit after each document."""
        in_cron = bool(self.env.context.get("ir_cron_progress_id"))
        for document in self:
            if not document._try_lock(states):
                continue
            try:
                with self.env.cr.savepoint():
                    getattr(document, method)(**kwargs)
            except Exception as error:
                _logger.exception("e-CF %s: %s failed", document.encf, method)
                with self.env.cr.savepoint():
                    document._processing_crashed(method, error)
            if in_cron:
                self.env["ir.cron"]._commit_progress(1)

    def _send_isolated(self, interactive=False):
        self._each_isolated(
            "_send", states=("to_send", "send_failed"), interactive=interactive
        )

    def _processing_crashed(self, method, error):
        """An unexpected error stopped the processing of one document. For a send,
        DGII may have received the document, so it waits for a person, and Retry
        asks DGII first (R52)."""
        self.ensure_one()
        message = self.env._(
            "Processing stopped on an unexpected error (%s).", type(error).__name__
        )
        if method == "_send":
            self.sudo().write(
                {"failure_kind": "timeout", "retry_count": self.retry_count + 1}
            )
            self._set_state("send_failed", message)
        self._flag_review(message)

    # ------------------------------------------------------------------
    # Sending (R49, R52, R58-R61, R95)
    # ------------------------------------------------------------------

    def _send(self, interactive=False):
        """Send each document to DGII. Never raises for DGII-side problems.

        Call it through `_send_after_commit` or `_send_isolated`, never inside a
        transaction that also numbers or posts moves."""
        for document in self:
            if document.state not in ("to_send", "send_failed"):
                continue
            if (
                document.failure_kind == "timeout"
                and not document._recover_after_timeout()
            ):
                continue
            if document.state not in ("to_send", "send_failed"):
                continue
            if document.is_rfce:
                document._send_rfce()
            else:
                document._send_full(interactive=interactive)

    def _handle_send_error(self, error, operation):
        """R52, R95: classify a failed send."""
        self.ensure_one()
        self.sudo().write(
            {"failure_kind": error.kind, "retry_count": self.retry_count + 1}
        )
        if error.kind == "unreachable":
            # Never reached DGII: stays to_send and is sent later (R95).
            if not self.sent_at:
                self.sudo().is_contingency = True
            self.sudo().next_check_at = fields.Datetime.now() + timedelta(
                minutes=backoff_minutes(self.retry_count - 1)
            )
            if self.state != "to_send":
                self._set_state("to_send", error.message)
        elif error.kind == "timeout":
            self._recover_after_timeout()
        else:
            self._set_state("send_failed", error.message)
            if error.kind == "auth":
                self._flag_review(error.message)

    def _send_full(self, interactive=False):
        self.ensure_one()
        url = self._url("recepcion/api/facturaselectronicas")
        files = {"xml": (self.filename, self._xml_bytes(), "text/xml")}
        try:
            response = self._client()._call(
                self.company_id, "POST", url, files=files, environment=self.environment
            )
        except DgiiError as error:
            self._log_exchange("send", url, error.status, error.body, error.message)
            self._handle_send_error(error, "send")
            return
        self._log_exchange("send", url, response.status_code, response.content)
        try:
            data = response.json()
        except ValueError:
            data = {}
        track_id = isinstance(data, dict) and (
            data.get("trackId") or data.get("TrackId")
        )
        if not track_id:
            message = extract_message(response.content) or self.env._(
                "No TrackId was returned."
            )
            self.sudo().write({"failure_kind": "error", "dgii_messages": message})
            self._set_state("send_failed", message)
            return
        self._accept_track_id(track_id)
        if interactive:
            self._sleep(2)
            self._check_status()

    def _accept_track_id(self, track_id, state="sent"):
        self.ensure_one()
        now = fields.Datetime.now()
        self.sudo().write(
            {
                "track_id": track_id,
                "sent_at": self.sent_at or now,
                "failure_kind": False,
                "check_count": 0,
                "next_check_at": now + timedelta(minutes=backoff_minutes(0)),
            }
        )
        self._set_state(state)

    @api.model
    def _sleep(self, seconds):
        time.sleep(seconds)

    def _recover_after_timeout(self):
        """R52: never re-send blindly; ask DGII which TrackIds it has.

        Returns True when the document may be (re-)sent now.
        """
        self.ensure_one()
        if self.is_rfce:
            return self._recover_rfce()
        if self.environment == "certecf":
            self._set_state(
                "send_failed", self.env._("The send timed out; check it manually.")
            )
            self._flag_review(
                self.env._("The send timed out in the certification environment.")
            )
            return False
        url = self._url("consultatrackids/api/trackids/consulta")
        params = {"rncemisor": self.company_id._l10n_do_ecf_rnc(), "encf": self.encf}
        try:
            response = self._client()._call(
                self.company_id, "GET", url, params=params, environment=self.environment
            )
        except DgiiError as error:
            self._log_exchange("trackids", url, error.status, error.body, error.message)
            self._set_state("send_failed", error.message)
            self._flag_review(error.message)
            return False
        self._log_exchange("trackids", url, response.status_code, response.content)
        try:
            data = response.json()
        except ValueError:
            data = None
        if (
            response.status_code == 400
            and isinstance(data, dict)
            and str(data.get("codigo")) == "0"
        ):
            # Explicit "not found": a re-send is allowed, after the back-off.
            self.sudo().failure_kind = False
            self._schedule_resend()
            if self.state != "to_send":
                self._set_state("to_send")
            return False
        if response.status_code != 200 or data is None:
            message = extract_message(response.content)
            self._set_state("send_failed", message)
            self._flag_review(message)
            return False
        entries = data if isinstance(data, list) else [data]
        entries = [e for e in entries if isinstance(e, dict) and e.get("trackId")]
        if not entries:
            self.sudo().failure_kind = False
            return True
        best = min(
            entries,
            key=lambda e: TRACK_PREFERENCE.get(
                TRACK_ESTADOS.get(
                    str(e.get("estado", "")).strip().lower().rstrip("."), ""
                ),
                9,
            ),
        )
        self._accept_track_id(best["trackId"])
        self._check_status()
        return False

    def _schedule_resend(self):
        self.ensure_one()
        self.sudo().next_check_at = fields.Datetime.now() + timedelta(
            minutes=backoff_minutes(self.retry_count)
        )

    # ------------------------------------------------------------------
    # Status (R50, R51, R53)
    # ------------------------------------------------------------------

    def _check_status(self):
        for document in self.filtered(lambda d: d.state == "sent" and d.track_id):
            document._check_status_one()

    def _check_status_one(self):
        self.ensure_one()
        url = self._url("consultaresultado/api/consultas/estado")
        now = fields.Datetime.now()
        try:
            response = self._client()._call(
                self.company_id,
                "GET",
                url,
                params={"trackid": self.track_id},
                environment=self.environment,
            )
        except DgiiError as error:
            self._log_exchange("status", url, error.status, error.body, error.message)
            self._plan_next_check(now)
            return
        self._log_exchange("status", url, response.status_code, response.content)
        try:
            data = response.json()
            code = int(str(data.get("codigo")).strip())
        except (ValueError, TypeError, AttributeError):
            data, code = None, None
        verdict = STATUS_CODES.get(code)
        if verdict is None:
            # R50: an unknown code or an empty body is an error, never "not found".
            self.sudo().dgii_messages = self.env._(
                "Unexpected status answer: %s", extract_message(response.content)
            )
            self._plan_next_check(now)
            return
        messages = "\n".join(parse_messages(data))
        self.sudo().write(
            {
                "dgii_code": str(code),
                "dgii_messages": messages or False,
                "received_at_dgii": data.get("fechaRecepcion") or False,
                "sequence_used": bool(data.get("secuenciaUtilizada")),
            }
        )
        if (
            verdict == "not_found"
            and self.sent_at
            and now - self.sent_at > timedelta(hours=1)
        ):
            self._set_state(
                "send_failed",
                self.env._("DGII does not know TrackId %s.", self.track_id),
            )
            self._flag_review(
                self.env._("DGII does not know TrackId %s.", self.track_id)
            )
            return
        if verdict in ("not_found", "in_process"):
            self._plan_next_check(now)
            return
        self.sudo().next_check_at = False
        self._set_state(verdict, messages or None)
        self._after_final_state()

    def _plan_next_check(self, now):
        self.ensure_one()
        self.sudo().write(
            {
                "last_check_at": now,
                "check_count": self.check_count + 1,
                "next_check_at": now
                + timedelta(minutes=backoff_minutes(self.check_count + 1)),
            }
        )
        if self.sent_at and now - self.sent_at > timedelta(hours=STATUS_STOP_HOURS):
            self.sudo().next_check_at = False
            self._flag_review(self.env._("DGII gave no final answer within 72 hours."))

    def _after_final_state(self):
        self.ensure_one()
        if self.state in ACCEPTED_STATES:
            # R67, R118.6: notes on 41, 43 and 47 are never delivered.
            if (
                self.ecf_type in DELIVERED_TYPES
                and self.base_type not in PURCHASE_TYPES
                and not self.is_rfce
                and not self.is_replacement
            ):
                self.sudo().delivery_state = "pending"
                self._deliver()
            else:
                self.sudo().delivery_state = "not_applicable"

    # ------------------------------------------------------------------
    # RFCE (R58-R61)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_build_rfce(self, signed_full):
        """R59, R60: the RFCE, copied from the signed full e-CF, signed itself."""
        self.ensure_one()
        header = xmltools.element_values(xmltools.parse(signed_full).find("Encabezado"))
        buyer = header.get("Comprador") or {}
        # TODO: a buyer name without tax ID counts as "no buyer data" (question 4 on
        # issue #6).
        if buyer.get("RNCComprador") or buyer.get("IdentificadorExtranjero"):
            buyer = {
                key: buyer.get(key)
                for key in (
                    "RNCComprador",
                    "IdentificadorExtranjero",
                    "RazonSocialComprador",
                )
            }
        else:
            buyer = None
        values = {
            "Encabezado": {
                "Version": "1.0",
                "IdDoc": header["IdDoc"],
                "Emisor": header["Emisor"],
                "Comprador": buyer,
                "Totales": header["Totales"],
                "CodigoSeguridadeCF": self.security_code,
            }
        }
        root = xmltools.build_document("RFCE", values)
        self.env["account.move"]._l10n_do_ecf_validate(root, "RFCE")
        signed, _value = self._client()._sign_xml(self.company_id, root)
        self._attach(f"RFCE-{self.filename}", signed, "rfce_attachment_id")
        return signed

    def _send_rfce(self):
        self.ensure_one()
        url = self._fc_url("recepcionfc/api/recepcion/ecf")
        files = {
            "xml": (
                self.filename,
                base64.b64decode(self.rfce_attachment_id.sudo().datas),
                "text/xml",
            )
        }
        try:
            response = self._client()._call(
                self.company_id, "POST", url, files=files, environment=self.environment
            )
        except DgiiError as error:
            self._log_exchange("rfce", url, error.status, error.body, error.message)
            self._handle_send_error(error, "rfce")
            return
        self._log_exchange("rfce", url, response.status_code, response.content)
        self.sudo().sent_at = self.sent_at or fields.Datetime.now()
        self._apply_rfce_answer(response)

    def _apply_rfce_answer(self, response):
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            message = extract_message(response.content)
            self.sudo().failure_kind = "error"
            self._set_state("send_failed", message)
            return False
        verdict = RFCE_STATES.get(str(data.get("estado", "")).strip().lower())
        messages = "\n".join(parse_messages(data))
        self.sudo().write(
            {
                "dgii_code": str(data.get("codigo", "")) or False,
                "dgii_messages": messages or False,
                "sequence_used": bool(data.get("secuenciaUtilizada")),
                "failure_kind": False,
                "next_check_at": False,
            }
        )
        if not verdict:
            self.sudo().failure_kind = "error"
            self._set_state(
                "send_failed", messages or extract_message(response.content)
            )
            return False
        self._set_state(verdict, messages or None)
        self._after_final_state()
        return True

    def _recover_rfce(self):
        """R61: ask DGII about the RFCE before any re-send."""
        url = self._fc_url("consultarfce/api/Consultas/Consulta")
        params = {
            "RNC_Emisor": self.company_id._l10n_do_ecf_rnc(),
            "ENCF": self.encf,
            "Cod_Seguridad_eCF": self.security_code,
        }
        try:
            response = self._client()._call(
                self.company_id, "GET", url, params=params, environment=self.environment
            )
        except DgiiError as error:
            self._log_exchange(
                "rfce_query", url, error.status, error.body, error.message
            )
            self._schedule_resend()
            return False
        self._log_exchange("rfce_query", url, response.status_code, response.content)
        try:
            data = response.json()
        except ValueError:
            data = None
        if (
            response.status_code == 200
            and isinstance(data, dict)
            and RFCE_STATES.get(str(data.get("estado", "")).strip().lower())
        ):
            self._apply_rfce_answer(response)
            return False
        # DGII does not know the RFCE: it is sent again after the back-off (R61).
        self.sudo().failure_kind = False
        self._schedule_resend()
        return False

    # ------------------------------------------------------------------
    # Delivery to electronic buyers (R63-R67)
    # ------------------------------------------------------------------

    def _directory_entry(self):
        """R63: DGII's directory, cached 24 hours per RNC and environment."""
        self.ensure_one()
        return self.env["l10n_do_ecf.directory"]._lookup(
            self.company_id, self.environment, self.buyer_rnc, log=self._log_exchange
        )

    def _deliver(self):
        for document in self:
            if document.delivery_state != "pending":
                continue
            if not document.buyer_rnc:
                document.sudo().delivery_state = "not_electronic"
                continue
            try:
                entry = document._directory_entry()
                if not entry.listed:
                    document.sudo().delivery_state = "not_electronic"
                    continue
                document._send_to_buyer(entry)
            except DgiiError as error:
                document._delivery_failed(error)

    def _send_to_buyer(self, entry):
        """R64, R65: send the same signed bytes and check the ARECF."""
        client = self._client()
        url = client._join_url(entry.url_reception, INBOUND_PATH_RECEPTION)
        files = {"xml": (self.filename, self._xml_bytes(), "text/xml")}
        auth = client._buyer_auth(entry.url_auth)
        if auth:
            response = client._call(
                self.company_id,
                "POST",
                url,
                files=files,
                environment=self.environment,
                auth=auth,
            )
        else:
            response = client._http(
                self.company_id, self.environment, "POST", url, files=files
            )
        self._log_exchange("delivery", url, response.status_code, response.content)
        if response.status_code != 200:
            raise DgiiError(
                self.env._(
                    "The buyer answered HTTP %(status)s: %(text)s",
                    status=response.status_code,
                    text=extract_message(response.content),
                ),
                status=response.status_code,
            )
        # R70a.4: the receipt time of an ARECF is the arrival of the buyer's answer.
        received_at = fields.Datetime.now()
        self._attach(f"ARECF-{self.filename}", response.content, "arecf_attachment_id")
        self._apply_arecf(response.content, received_at=received_at)

    def _apply_arecf(self, data, received_at=None):
        """R65, R70a: apply a buyer's ARECF received at `received_at` (naive UTC;
        default now), or keep it for review."""
        self.ensure_one()
        received_at = received_at or fields.Datetime.now()
        try:
            root, certificate = xmldsig.verify(data)
        except xmldsig.SignatureError as error:
            self.sudo().write(
                {"delivery_state": "delivery_error", "delivery_reason": str(error)}
            )
            return
        detail = root.find("DetalleAcusedeRecibo")
        values = {}
        if detail is not None:
            values = {child.tag: (child.text or "").strip() for child in detail}
        expected = {
            "RNCEmisor": self.company_id._l10n_do_ecf_rnc(),
            "RNCComprador": self.buyer_rnc,
            "eNCF": self.encf,
        }
        mismatched = [
            key for key, value in expected.items() if values.get(key) != value
        ]
        if root.tag != "ARECF" or mismatched:
            self.sudo().write(
                {
                    "delivery_state": "delivery_error",
                    "delivery_reason": self.env._(
                        "The receipt does not match: %s",
                        ", ".join(mismatched or ["ARECF"]),
                    ),
                }
            )
            return
        signed_at = self._response_signed_at(values.get("FechaHoraAcuseRecibo"))
        outcome = self._signer_outcome(
            certificate,
            xmldsig.chain_certificates(root, certificate),
            signed_at,
            received_at,
        )
        if not outcome.trusted:
            # R70a: a valid signature by a key not trusted for the buyer, or held
            # by the revocation check (revocation RV1, RV3).
            self.sudo().write(
                {"delivery_state": "received_unverified", "delivery_reason": False}
            )
            self._create_review(
                "arecf",
                data,
                values,
                certificate,
                received_at,
                outcome=outcome,
                signed_at=signed_at,
            )
            return
        self._apply_arecf_values(values)

    def _apply_arecf_values(self, values):
        """R65: the delivery state from the ARECF's Estado."""
        self.ensure_one()
        if values.get("Estado") == "0":
            self.sudo().write({"delivery_state": "received", "delivery_reason": False})
        else:
            reasons = {
                "1": self.env._("specification error"),
                "2": self.env._("signature error"),
                "3": self.env._("duplicate submission"),
                "4": self.env._("buyer RNC does not match"),
            }
            code = values.get("CodigoMotivoNoRecibido")
            self.sudo().write(
                {
                    "delivery_state": "not_received",
                    "delivery_reason": f"{code}: {reasons.get(code, '')}"
                    if code
                    else False,
                }
            )

    def _delivery_failed(self, error):
        """R66: transport problems are retried with back-off, then reviewed."""
        self.ensure_one()
        now = fields.Datetime.now()
        count = self.delivery_count + 1
        values = {"delivery_count": count, "delivery_reason": error.message}
        first = self.sent_at or now
        if now - first > timedelta(hours=DELIVERY_MAX_HOURS):
            values.update(
                {"delivery_state": "delivery_error", "delivery_next_at": False}
            )
            self.sudo().write(values)
            self._flag_review(error.message)
            return
        values["delivery_next_at"] = now + timedelta(minutes=backoff_minutes(count - 1))
        self.sudo().write(values)

    # ------------------------------------------------------------------
    # Scheduled processing (R51, R95, R96)
    # ------------------------------------------------------------------

    @api.model
    def _cron_process(self):
        now = fields.Datetime.now()
        companies = self.env["res.company"].search([("l10n_do_ecf_enabled", "=", True)])
        for company in companies.filtered(lambda c: not c.l10n_do_ecf_offline):
            self._cron_send_company(company, now)
        due = self.search(
            [
                ("state", "=", "sent"),
                ("next_check_at", "!=", False),
                ("next_check_at", "<=", now),
            ],
            order="next_check_at, id",
        )
        due.filtered(lambda d: not d.company_id.l10n_do_ecf_offline)._each_isolated(
            "_check_status", states=("sent",)
        )
        pending = self.search(
            [("delivery_state", "=", "pending"), ("delivery_next_at", "<=", now)],
            order="id",
        )
        pending._each_isolated("_deliver")
        self._cron_flag_stale(now)

    @api.model
    def _cron_send_company(self, company, now):
        """R95: oldest first, at most `send rate` documents per run (one minute)."""
        limit = max(company.l10n_do_ecf_send_rate, 1)
        documents = self.search(
            [
                ("company_id", "=", company.id),
                ("state", "=", "to_send"),
                ("environment", "=", company.l10n_do_ecf_environment),
                "|",
                ("next_check_at", "=", False),
                ("next_check_at", "<=", now),
            ],
            order="signed_at, id",
            limit=limit,
        )
        documents._send_isolated()

    @api.model
    def _cron_flag_stale(self, now):
        """R96: documents left in to_send for more than 72 hours after signing."""
        stale = self.search(
            [
                ("state", "=", "to_send"),
                ("needs_review", "=", False),
                ("signed_at", "<", now - timedelta(hours=STATUS_STOP_HOURS)),
            ]
        )
        for document in stale:
            document._flag_review(
                self.env._(
                    "The e-CF %s was not sent to DGII within 72 hours.", document.encf
                )
            )

    # ------------------------------------------------------------------
    # Inbound commercial approval (R69, R71)
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Who signed a buyer response (R70a)
    # ------------------------------------------------------------------

    def _signer_is_trusted(
        self, certificate, intermediates=(), signed_at=None, received_at=None
    ):
        """R70a.1 and the revocation checks (RV1, RV3): see `_signer_outcome`."""
        return self._signer_outcome(
            certificate, intermediates, signed_at, received_at
        ).trusted

    def _signer_outcome(
        self,
        certificate,
        intermediates=(),
        signed_at=None,
        received_at=None,
        at=None,
        received_after=None,
    ):
        """R70a.1: the signing certificate is trusted for the buyer when (a) its
        SHA-256 fingerprint is pinned on the buyer, or (b) it names the e-CF's
        RNCComprador (R70a.9) and chains to a trusted root of the e-CF's company
        or of every company (R70a.2, R70a.3). Both need the time rules (R70a.4)
        and the key-usage rule (R70a.5).

        Revocation (specs/l10n_do_ecf_revocation.md): when the certificates of
        KeyInfo give the signer a path to an applicable root, every certificate
        of it but the root is checked against the cached CRLs (RV2, RV13). A
        signer trusted through the chain (b) also needs every result `clear`
        (RV1); a pinned one (a) is held only by a `revoked` result (RV3).

        :param intermediates: the other certificates of the response's KeyInfo.
        :param signed_at: the response's signing time, naive UTC (or None).
        :param received_at: when the module received it, naive UTC (default now).
        :param at: the time of the revocation check (default `received_at`, RV4).
        :param received_after: for a re-check, only CRLs whose nextUpdate is
            after this time count (RV17).
        :return: a SignerOutcome.
        """
        self.ensure_one()
        received_at = received_at or fields.Datetime.now()
        at = at or received_at
        intermediates = list(intermediates)
        fingerprint = xmldsig.certificate_fingerprint(certificate)
        partner = self.move_id.commercial_partner_id.sudo()
        roots = self.env["l10n_do_ecf.trusted.root"]._l10n_do_ecf_certificates(
            self.company_id
        )
        branch = path = None
        if fingerprint in partner.l10n_do_ecf_trusted_certificate_ids.mapped(
            "fingerprint"
        ):
            error = pki.pin_error(certificate, signed_at, received_at)
            if not error:
                # RV3: a pinned signer is checked only when KeyInfo gives it a path.
                branch = "pin"
                path = pki.chain_path(
                    certificate, intermediates, roots, signed_at, received_at
                )[0]
            else:
                _logger.info(
                    "e-CF %s: the response's signer is pinned on the buyer but not "
                    "trusted (%s)",
                    self.encf,
                    error,
                )
        if not branch:
            if not pki.names_buyer(certificate, self.buyer_rnc):
                return SignerOutcome(False, None, None, [], None, [])
            path, error = pki.chain_path(
                certificate, intermediates, roots, signed_at, received_at
            )
            if error:
                _logger.info(
                    "e-CF %s: the response's signer names the buyer but is not "
                    "trusted (%s)",
                    self.encf,
                    error,
                )
                return SignerOutcome(False, None, None, [], None, [])
            branch = "chain"
        Sources = self.env["l10n_do_ecf.revocation.source"].sudo()
        results, created = [], Sources
        if path:
            results, created = Sources._check_path(
                self.company_id, path, at, received_after=received_after
            )
        if branch == "pin":
            held = [r for r in results if r["result"] == "revoked"]
        else:
            held = [r for r in results if r["result"] != "clear"]
        if held:
            _logger.info(
                "e-CF %s: the response's signer is held by the revocation check (%s)",
                self.encf,
                ", ".join(f"{r['certificate_subject']}: {r['result']}" for r in held),
            )
        return SignerOutcome(not held, branch, path, results, created, held)

    def _revocation_snapshot(self, kind):
        """RV17: the e-CF's state that a held response is compared with."""
        self.ensure_one()
        state = self.approval_state if kind == "acecf" else self.delivery_state
        return (self.state or "", state or "")

    @api.model
    def _response_signed_at(self, text):
        """R70a: a response's dd-MM-yyyy HH:mm:ss Dominican time as naive UTC, or
        None when it is missing or malformed."""
        try:
            local = datetime.strptime((text or "").strip(), "%d-%m-%Y %H:%M:%S")
        except ValueError:
            return None
        return local.replace(tzinfo=DO_TZ).astimezone(timezone.utc).replace(tzinfo=None)

    def _create_review(
        self,
        kind,
        data,
        values,
        certificate,
        received_at=None,
        outcome=None,
        signed_at=None,
    ):
        """R70a: keep a validly signed response of an untrusted signer for review,
        with an activity on the move; the e-CF's states do not change.

        Revocation (RV14, RV17): a response held by the revocation check keeps
        its results, its signing time and a snapshot of the e-CF's state, and
        the activity names the reason."""
        self.ensure_one()
        held = outcome.held if outcome else []
        snapshot = self._revocation_snapshot(kind)
        Result = self.env["l10n_do_ecf.revocation.result"]
        response = (
            self.env["l10n_do_ecf.response"]
            .sudo()
            .create(
                {
                    "document_id": self.id,
                    "kind": kind,
                    "signer_subject": xmldsig.certificate_subject(certificate),
                    "signer_serial": xmldsig.certificate_serial(certificate),
                    "signer_fingerprint": xmldsig.certificate_fingerprint(certificate),
                    "estado": values.get("Estado"),
                    "reason": values.get("DetalleMotivoRechazo")
                    or values.get("CodigoMotivoNoRecibido"),
                    "values_json": json.dumps(values),
                    "received_at": received_at or fields.Datetime.now(),
                    "signed_at": signed_at,
                    "snapshot_document_state": snapshot[0],
                    "snapshot_state": snapshot[1],
                    "revocation_result_ids": [
                        Command.create(Result._vals(result)) for result in held
                    ],
                }
            )
        )
        if outcome and outcome.created:
            outcome.created.sudo().write({"first_seen_response_id": response.id})
        response.attachment_id = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": f"{kind.upper()}-{self.filename}",
                    "raw": data,
                    "mimetype": "application/xml",
                    "res_model": response._name,
                    "res_id": response.id,
                    "company_id": self.company_id.id,
                }
            )
        )
        if held:
            note = self.env._(
                "A signed %(kind)s for e-CF %(encf)s waits for review because of "
                "the revocation check: %(reasons)s (%(subject)s, SHA-256 "
                "%(fingerprint)s). It is accepted automatically if the list "
                "becomes available and shows no revocation; otherwise accept or "
                "reject it in the e-CF responses.",
                kind=kind.upper(),
                encf=self.encf,
                reasons="; ".join(self._revocation_reason(result) for result in held),
                subject=response.signer_subject,
                fingerprint=response.signer_fingerprint,
            )
        else:
            note = self.env._(
                "A signed %(kind)s for e-CF %(encf)s came from a certificate that "
                "is not trusted for this buyer (%(subject)s, SHA-256 "
                "%(fingerprint)s). Accept or reject it in the e-CF responses.",
                kind=kind.upper(),
                encf=self.encf,
                subject=response.signer_subject,
                fingerprint=response.signer_fingerprint,
            )
        response.activity_id = self.move_id.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=self.env._("Buyer response to review"),
            note=note,
            user_id=self.company_id._l10n_do_ecf_manager().id,
        )
        return response

    def _revocation_reason(self, result):
        """RV14: a result in plain words."""
        issuer = result.get("issuer_subject") or ""
        kind = result.get("result")
        if kind == "revoked":
            date = result.get("revocation_date")
            date = date.strftime("%d-%m-%Y") if date else "?"
            if result.get("is_leaf"):
                return self.env._("the signer's certificate was revoked on %s", date)
            return self.env._(
                "the certificate %(subject)s was revoked on %(date)s",
                subject=result.get("certificate_subject"),
                date=date,
            )
        if kind == "stale":
            return self.env._("the revocation list of %s is out of date", issuer)
        if kind == "missing":
            return self.env._("no revocation list of %s could be downloaded", issuer)
        return self.env._("%s publishes no revocation list", issuer)

    def _receive_acecf(self, data, values, certificate, received_at=None):
        """R69, R70a: apply a checked ACECF received at `received_at` (naive UTC;
        default now), or keep it for review."""
        self.ensure_one()
        received_at = received_at or fields.Datetime.now()
        signed_at = self._response_signed_at(values.get("FechaHoraAprobacionComercial"))
        outcome = self._signer_outcome(
            certificate,
            xmldsig.chain_certificates(xmltools.parse(data), certificate),
            signed_at,
            received_at,
        )
        if outcome.trusted:
            self._apply_acecf(data, values)
            return True
        self._create_review(
            "acecf",
            data,
            values,
            certificate,
            received_at,
            outcome=outcome,
            signed_at=signed_at,
        )
        return False

    def _apply_acecf(self, data, values):
        self.ensure_one()
        self._attach(f"ACECF-{self.filename}", data, "acecf_attachment_id")
        if values.get("Estado") == "1":
            self.sudo().write({"approval_state": "approved", "approval_reason": False})
            self.move_id._message_log(
                body=self.env._("The buyer approved e-CF %s.", self.encf)
            )
            return
        reason = values.get("DetalleMotivoRechazo") or ""
        self.sudo().write({"approval_state": "refused", "approval_reason": reason})
        move = self.move_id
        move._message_log(
            body=self.env._(
                "The buyer refused e-CF %(encf)s: %(reason)s",
                encf=self.encf,
                reason=reason,
            )
        )
        move.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=self.env._("e-CF refused by the buyer"),
            note=self.env._(
                "The buyer refused e-CF %(encf)s (%(reason)s). Consider issuing a "
                "credit "
                "note with modification code 1.",
                encf=self.encf,
                reason=reason,
            ),
            user_id=(move.invoice_user_id or self.company_id._l10n_do_ecf_manager()).id,
        )

    @api.model
    def _final_states(self):
        return FINAL_STATES

    def action_check_status(self):
        self._check_status()


class L10nDoEcfExchange(models.Model):
    """R56: every DGII or buyer exchange of a document, for audit."""

    _name = "l10n_do_ecf.exchange"
    _description = "e-CF exchange with DGII or a buyer"
    _order = "id desc"

    document_id = fields.Many2one(
        "l10n_do_ecf.document", index=True, ondelete="restrict"
    )
    annulment_id = fields.Many2one(
        "l10n_do_ecf.annulment", index=True, ondelete="restrict"
    )
    operation = fields.Char(readonly=True)
    url = fields.Char(readonly=True)
    status_code = fields.Integer(readonly=True)
    body = fields.Text(readonly=True)
    error = fields.Text(readonly=True)
    exchange_date = fields.Datetime(default=fields.Datetime.now, readonly=True)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(
            self.env._("e-CF exchanges are kept for ten years and cannot be deleted.")
        )
