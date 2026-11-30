"""The received e-CF record and the reception service's processing (spec R8-R18,
R57-R61)."""

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL

from odoo.addons.l10n_do_ecf.const import ENVIRONMENTS
from odoo.addons.l10n_do_ecf.models.account_move import DO_TZ
from odoo.addons.l10n_do_ecf.tools import xmldsig, xmltools

from ..const import (
    APPROVAL_DECISIONS,
    MISMATCH_REASON_MAX,
    BILL_STATES,
    DGII_ACCEPTED,
    DGII_APPROVAL_STATES,
    DGII_STATES,
    NOT_RECEIVED_CODES,
    REASON_CODES,
    RECEIPT_STATES,
    SUPPLIER_STATES,
)
from ..tools import xmlcheck
from ..tools.xmlcheck import CheckError, text

_logger = logging.getLogger(__name__)


def _parse_date(value):
    try:
        return datetime.strptime(value, "%d-%m-%Y").date()
    except (TypeError, ValueError):
        return False


def _parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


class L10nDoEcfReceived(models.Model):
    _name = "l10n_do_ecf.received"
    _description = "Received e-CF"
    _inherit = [
        "mail.thread",
        "mail.activity.mixin",
        "l10n_do_ecf.received.dgii.mixin",
        "l10n_do_ecf.received.bill.mixin",
        "l10n_do_ecf.received.approval.mixin",
    ]
    _order = "id desc"
    _rec_name = "encf"
    _check_company_auto = True

    # R14, Data: one record per (company, environment, supplier, e-NCF, file).
    _unique_file = models.UniqueIndex(
        "(company_id, environment, supplier_rnc, encf, xml_sha256)"
    )

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    environment = fields.Selection(ENVIRONMENTS, required=True, readonly=True)
    is_test_environment = fields.Boolean(
        string="Test environment",
        compute="_compute_is_test_environment",
        store=True,
        help="Received in pre-certification or certification: its bill can never "
        "be posted.",
    )
    supplier_rnc = fields.Char(string="Supplier RNC", readonly=True, index=True)
    supplier_name = fields.Char(readonly=True)
    buyer_rnc = fields.Char(
        string="Buyer RNC (as written)", readonly=True, help="RNCComprador"
    )
    ecf_type = fields.Char(string="Type", readonly=True)
    encf = fields.Char(string="e-NCF", readonly=True, index=True)
    issue_date = fields.Date(readonly=True)
    issue_date_text = fields.Char(string="FechaEmision", readonly=True)
    total_text = fields.Char(string="MontoTotal (as written)", readonly=True)
    total_amount = fields.Float(string="Total", readonly=True)
    currency_code = fields.Char(string="Currency", readonly=True)
    security_code = fields.Char(readonly=True)
    signed_at_text = fields.Char(string="FechaHoraFirma", readonly=True)
    xml_attachment_id = fields.Many2one(
        "ir.attachment", string="Received XML", readonly=True
    )
    xml_sha256 = fields.Char(string="XML SHA-256", readonly=True, index=True)
    filename = fields.Char(readonly=True)
    received_at = fields.Datetime(readonly=True, index=True)
    client_ip = fields.Char(string="Client IP", readonly=True)
    receipt_state = fields.Selection(
        RECEIPT_STATES, string="Receipt verdict", readonly=True, index=True
    )
    reason_code = fields.Selection(
        NOT_RECEIVED_CODES, string="Reason not received", readonly=True
    )
    internal_reason = fields.Text(
        readonly=True, help="Why the document was not received. Never sent back."
    )
    arecf_attachment_id = fields.Many2one(
        "ir.attachment", string="Receipt (ARECF)", readonly=True
    )
    indentation_removed = fields.Boolean(
        string="Signature verified after removing indentation", readonly=True
    )
    signer_subject = fields.Char(readonly=True)
    signer_serial = fields.Char(string="Signer certificate serial", readonly=True)
    signer_valid_from = fields.Datetime(readonly=True)
    signer_valid_to = fields.Datetime(readonly=True)
    signer_fingerprint = fields.Char(
        string="Signer certificate SHA-256", readonly=True
    )

    # R30-R32
    dgii_state = fields.Selection(
        DGII_STATES, string="DGII status", readonly=True, index=True
    )
    dgii_last_check_at = fields.Datetime(string="Last DGII check", readonly=True)
    dgii_next_check_at = fields.Datetime(
        string="Next DGII check", readonly=True, index=True
    )
    dgii_check_count = fields.Integer(string="DGII checks", readonly=True)
    # R30, R61: DGII's last answer (codigo 0, 1 or 2), its texts and its time.
    # Errors and unexpected answers never replace it.
    dgii_answer = fields.Text(string="DGII's last answer", readonly=True)
    dgii_answer_at = fields.Datetime(string="DGII's last answer at", readonly=True)
    dgii_last_answer = fields.Char(
        string="DGII says",
        readonly=True,
        help="The estado and mensaje of DGII's last answer about the document.",
    )
    dgii_error = fields.Text(
        string="Last DGII check error",
        readonly=True,
        help="Transport errors and unexpected answers of the last check.",
    )
    dgii_total = fields.Char(string="Total according to DGII", readonly=True)
    dgii_issue_date = fields.Char(string="Issue date according to DGII", readonly=True)
    dgii_security_code = fields.Char(
        string="Security code according to DGII", readonly=True
    )

    # R41
    withholding_itbis = fields.Float(string="Declared ITBIS withheld", readonly=True)
    withholding_isr = fields.Float(string="Declared ISR withheld", readonly=True)

    # R44
    modified_ncf = fields.Char(string="Modified NCF", readonly=True)
    modification_code = fields.Char(readonly=True)
    modification_reason = fields.Char(readonly=True)

    # R33, R52
    bill_id = fields.Many2one(
        "account.move", readonly=True, ondelete="set null", index=True
    )
    bill_partner_id = fields.Many2one(
        related="bill_id.partner_id", string="Bill partner"
    )
    bill_state = fields.Selection(BILL_STATES, default="none", readonly=True)
    bill_error = fields.Text(readonly=True, groups="account.group_account_user")
    bill_note = fields.Char(readonly=True)
    bill_attempted = fields.Boolean(readonly=True)

    # R48, R60
    reason_ids = fields.One2many(
        "l10n_do_ecf.received.reason", "received_id", string="Review reasons"
    )
    needs_review = fields.Boolean(
        compute="_compute_needs_review", store=True, index=True
    )
    open_reasons_text = fields.Text(
        string="Open review reasons", compute="_compute_open_reasons_text"
    )
    mismatch_open = fields.Boolean(
        string="DGII data mismatch open", compute="_compute_open_reasons_text"
    )

    # R53-R56
    approval_decision = fields.Selection(
        APPROVAL_DECISIONS, string="Commercial decision", readonly=True
    )
    approval_reason = fields.Char(string="Rejection reason", readonly=True)
    approval_decided_at = fields.Datetime(string="Decided at", readonly=True)
    approval_decided_by_id = fields.Many2one(
        "res.users", string="Decided by", readonly=True
    )
    acecf_attachment_id = fields.Many2one(
        "ir.attachment", string="Commercial approval (ACECF)", readonly=True
    )
    supplier_state = fields.Selection(
        SUPPLIER_STATES, string="Delivery to the supplier", readonly=True
    )
    supplier_answer = fields.Text(string="Supplier's answer", readonly=True)
    supplier_count = fields.Integer(string="Delivery attempts", readonly=True)
    supplier_first_at = fields.Datetime(readonly=True)
    supplier_next_at = fields.Datetime(readonly=True, index=True)
    dgii_approval_state = fields.Selection(
        DGII_APPROVAL_STATES, string="Copy to DGII", readonly=True
    )
    dgii_approval_answer = fields.Text(string="DGII's answer", readonly=True)
    dgii_approval_count = fields.Integer(readonly=True)
    dgii_approval_first_at = fields.Datetime(readonly=True)
    dgii_approval_next_at = fields.Datetime(readonly=True, index=True)
    approval_needs_review = fields.Boolean(
        string="Approval needs review",
        readonly=True,
        help="An ACECF could not be delivered within 72 hours.",
    )
    can_decide = fields.Boolean(compute="_compute_can_decide")
    approval_pending = fields.Boolean(
        compute="_compute_can_decide", search="_search_approval_pending"
    )

    @api.depends(
        "receipt_state",
        "dgii_state",
        "environment",
        "company_id.l10n_do_ecf_environment",
        "approval_decision",
    )
    def _compute_can_decide(self):
        """R53: received, accepted by DGII, in the company's current
        environment, and no decision yet."""
        for record in self:
            pending = (
                record.receipt_state == "received"
                and record.dgii_state in DGII_ACCEPTED
                and not record.approval_decision
            )
            record.approval_pending = pending
            record.can_decide = pending and (
                record.environment == record.company_id.l10n_do_ecf_environment
            )

    def _search_approval_pending(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        domain = [
            ("receipt_state", "=", "received"),
            ("dgii_state", "in", list(DGII_ACCEPTED)),
            ("approval_decision", "=", False),
        ]
        if (operator == "=") == value:
            return domain
        return ["!", *domain]

    @api.depends("environment")
    def _compute_is_test_environment(self):
        for record in self:
            record.is_test_environment = record.environment != "ecf"

    @api.depends("reason_ids.is_open", "reason_ids.message")
    def _compute_needs_review(self):
        for record in self:
            record.needs_review = bool(record.reason_ids.filtered("is_open"))

    @api.depends("reason_ids.is_open", "reason_ids.message")
    def _compute_open_reasons_text(self):
        for record in self:
            open_reasons = record.reason_ids.filtered("is_open")
            record.open_reasons_text = "\n".join(open_reasons.mapped("display_name"))
            record.mismatch_open = "dgii_data_mismatch" in open_reasons.mapped("code")

    @api.depends("supplier_rnc", "encf")
    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.encf or ''} ({record.supplier_rnc or ''})"

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R57: received e-CF are kept for ten years; nobody deletes them."""
        raise UserError(
            self.env._("Received e-CF are kept for ten years and cannot be deleted.")
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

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

    def _xml_bytes(self):
        self.ensure_one()
        return self.xml_attachment_id.sudo().raw

    def _xml_root(self):
        return xmlcheck.parse_inbound(self._xml_bytes())

    @api.model
    def _now_dominican(self):
        """R15, R54: now in America/Santo_Domingo, dd-MM-yyyy HH:mm:ss."""
        moment = fields.Datetime.now().replace(tzinfo=timezone.utc).astimezone(DO_TZ)
        return moment.strftime("%d-%m-%Y %H:%M:%S")

    def _add_reason(self, code, message, line_number=0, bill=None, check_key=None):
        """R60: add an open review reason (once per code, line and check)."""
        self.ensure_one()
        existing = self.reason_ids.filtered(
            lambda r: r.is_open
            and r.code == code
            and r.line_number == line_number
            and (r.check_key or False) == (check_key or False)
        )
        if existing:
            return existing
        return (
            self.env["l10n_do_ecf.received.reason"]
            .sudo()
            .create(
                {
                    "received_id": self.id,
                    "bill_id": (bill or self.bill_id).id,
                    "code": code,
                    "line_number": line_number,
                    "message": message,
                    "check_key": check_key,
                }
            )
        )

    @api.model
    def _reason_label(self, code):
        return dict(REASON_CODES).get(code, code)

    def _schedule_review(self, note):
        """R50: an activity for the responsible user, on the bill (or on the
        record while there is no bill). No responsible user: no activity."""
        for record in self:
            user = record.company_id.l10n_do_ecf_rcv_responsible_id
            if not user:
                continue
            target = record.bill_id or record
            target.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.env._("Review received e-CF"),
                note=note,
                user_id=user.id,
            )

    def _schedule_for_managers(self, summary, note):
        """R17: an activity for each accounting manager of the company."""
        self.ensure_one()
        group = self.env.ref("account.group_account_manager")
        managers = group.sudo().all_user_ids.filtered(
            lambda user: not user.share and self.company_id in user.company_ids
        )
        for user in managers or self.env.user:
            if self.activity_ids.filtered(
                lambda a, user=user: a.user_id == user and a.summary == summary
            ):
                continue
            self.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=summary,
                note=note,
                user_id=user.id,
            )

    # ------------------------------------------------------------------
    # Reception (R8-R18)
    # ------------------------------------------------------------------

    @api.model
    def _reception_company(self, buyer_rnc):
        """R9: the company with reception on whose RNC is RNCComprador; else the
        only company with reception on; else none."""
        companies = self.env["res.company"].search(
            [("l10n_do_ecf_rcv_enabled", "=", True), ("l10n_do_ecf_enabled", "=", True)]
        )
        matching = companies.filtered(lambda c: c._l10n_do_ecf_rnc() == buyer_rnc)
        if matching:
            return matching[:1]
        if len(companies) == 1:
            return companies
        return self.env["res.company"]

    @api.model
    def _lock_document(self, company, environment, supplier_rnc, encf):
        """R14: one reception of a given (company, environment, supplier, e-NCF)
        at a time, so that two different files cannot both be received."""
        key = f"l10n_do_ecf_receiver|{company.id}|{environment}|{supplier_rnc}|{encf}"
        number = int.from_bytes(
            hashlib.sha256(key.encode()).digest()[:8], "big", signed=True
        )
        self.env.cr.execute(SQL("SELECT pg_advisory_xact_lock(%s)", number))

    @api.model
    def _receive_inbound(self, data, client_ip, authenticate):
        """Process one delivered e-CF (R8 steps 4-11). Runs in a transaction of
        its own that the caller commits before answering (R16).

        :param authenticate: callable(env, certificate fingerprint) -> bool (R7)
        :returns: dict with the HTTP status, the body and the log values.
        """
        try:
            root = xmlcheck.parse_inbound(data)
        except CheckError as error:
            return {"status": 400, "internal_reason": str(error)}
        supplier_rnc = text(root, "Encabezado/Emisor/RNCEmisor")
        encf = text(root, "Encabezado/IdDoc/eNCF")
        if root.tag != "ECF":
            return {"status": 400, "internal_reason": f"root element {root.tag}"}
        if not xmlcheck.RNC_RE.match(supplier_rnc) or not (
            xmlcheck.ENCF_SHAPE_RE.match(encf)
        ):
            return {"status": 400, "internal_reason": "RNCEmisor or eNCF unreadable"}
        buyer_rnc = text(root, "Encabezado/Comprador/RNCComprador")
        company = self._reception_company(buyer_rnc)
        if not company:
            return {
                "status": 400,
                "encf": encf,
                "internal_reason": "no receiving company for RNCComprador",
            }
        log = {"company_id": company.id, "encf": encf}
        if company.l10n_do_ecf_inbound_auth:
            # R8 step 6, R20: the signer, found among the certificates of
            # KeyInfo (the signer and, often, its chain).
            certificate = xmlcheck.authentication_signer(root)
            fingerprint = (
                xmldsig.certificate_fingerprint(certificate) if certificate else ""
            )
            if not authenticate(self.env, fingerprint):
                return {
                    **log,
                    "status": 401,
                    "internal_reason": "missing, unknown or expired token, or a "
                    "token of another certificate",
                }
        environment = company.l10n_do_ecf_environment
        sha256 = hashlib.sha256(data).hexdigest()
        self._lock_document(company, environment, supplier_rnc, encf)
        key = [
            ("company_id", "=", company.id),
            ("environment", "=", environment),
            ("supplier_rnc", "=", supplier_rnc),
            ("encf", "=", encf),
        ]
        same = self.search([*key, ("xml_sha256", "=", sha256)], limit=1)
        if same.arecf_attachment_id:
            # R14: the earlier receipt, byte for byte.
            return {
                **log,
                "status": 200,
                "body": same.arecf_attachment_id.sudo().raw,
                "verdict": same.receipt_state,
                "reason_code": same.reason_code,
                "internal_reason": "repeated file: earlier receipt sent again",
            }
        record = same or self._create_from_inbound(
            company, root, data, sha256, client_ip
        )
        duplicate = self.search_count(
            [
                *key,
                ("id", "!=", record.id),
                ("receipt_state", "in", ("received", "unanswered")),
            ],
            limit=1,
        )
        code, reason = record._check_received(root, company, duplicate)
        return {**log, **record._answer(code, reason)}

    @api.model
    def _create_from_inbound(self, company, root, data, sha256, client_ip):
        """R16, R61: the record with the file exactly as received."""
        supplier_rnc = text(root, "Encabezado/Emisor/RNCEmisor")
        encf = text(root, "Encabezado/IdDoc/eNCF")
        issue_text = text(root, "Encabezado/Emisor/FechaEmision")
        signature_value = "".join(
            (root.findtext(f".//{{{xmlcheck.DS_NS}}}SignatureValue") or "").split()
        )
        record = self.create(
            {
                "company_id": company.id,
                "environment": company.l10n_do_ecf_environment,
                "supplier_rnc": supplier_rnc,
                "supplier_name": text(root, "Encabezado/Emisor/RazonSocialEmisor"),
                "buyer_rnc": text(root, "Encabezado/Comprador/RNCComprador"),
                "ecf_type": text(root, "Encabezado/IdDoc/TipoeCF"),
                "encf": encf,
                "issue_date_text": issue_text,
                "issue_date": _parse_date(issue_text),
                "total_text": text(root, "Encabezado/Totales/MontoTotal"),
                "total_amount": _parse_float(
                    text(root, "Encabezado/Totales/MontoTotal")
                ),
                "currency_code": text(root, "Encabezado/OtraMoneda/TipoMoneda")
                or "DOP",
                "security_code": xmldsig.security_code(signature_value),
                "signed_at_text": text(root, "FechaHoraFirma"),
                "xml_sha256": sha256,
                "filename": f"{supplier_rnc}{encf}.xml",
                "received_at": fields.Datetime.now(),
                "client_ip": client_ip,
                "receipt_state": "unanswered",
            }
        )
        record._attach(record.filename, data, "xml_attachment_id")
        return record

    def _check_received(self, root, company, duplicate):
        """R8 steps 7-10: the CodigoMotivoNoRecibido, or None when received;
        and the internal reason."""
        self.ensure_one()
        if duplicate:
            return "3", "another file with this e-NCF was already received"
        buyer_rnc = text(root, "Encabezado/Comprador/RNCComprador")
        if not buyer_rnc or buyer_rnc != company._l10n_do_ecf_rnc():
            return "4", f"RNCComprador {buyer_rnc or '(absent)'} is not the company's"
        try:
            xmlcheck.check_signature_structure(root)
        except CheckError as error:
            return "2", str(error)
        try:
            xmlcheck.check_specification(root)
        except CheckError as error:
            return "1", str(error)
        try:
            certificate, indentation_removed = xmlcheck.verify_signature(root)
        except CheckError as error:
            return "2", str(error)
        valid_from, valid_to = xmlcheck.certificate_validity(certificate)
        self.write(
            {
                "indentation_removed": indentation_removed,
                "signer_subject": xmldsig.certificate_subject(certificate),
                "signer_serial": xmldsig.certificate_serial(certificate),
                "signer_valid_from": valid_from,
                "signer_valid_to": valid_to,
                "signer_fingerprint": xmldsig.certificate_fingerprint(certificate),
            }
        )
        return None, None

    def _answer(self, code, reason):
        """R8 step 11, R15, R17: sign the ARECF, or keep the record unanswered."""
        self.ensure_one()
        company = self.company_id
        problems = company._l10n_do_ecf_certificate_problems()
        if problems:
            self.write(
                {
                    "receipt_state": "unanswered",
                    "reason_code": code or False,
                    "internal_reason": "\n".join(filter(None, [reason, *problems])),
                }
            )
            self._schedule_for_managers(
                self.env._("Received e-CF not answered"),
                self.env._(
                    "The receipt of e-CF %(encf)s could not be signed: %(problems)s",
                    encf=self.encf,
                    problems=" ".join(problems),
                ),
            )
            return {
                "status": 503,
                "verdict": "unanswered",
                "reason_code": code,
                "internal_reason": "the company cannot sign: " + " ".join(problems),
            }
        signed = self._build_arecf(code)
        self._attach(f"ARECF{self.filename}", signed, "arecf_attachment_id")
        values = {
            "receipt_state": "not_received" if code else "received",
            "reason_code": code or False,
            "internal_reason": reason or False,
        }
        if not code:
            values.update(self._initial_dgii_values())
        self.write(values)
        if not code:
            self.env.ref("l10n_do_ecf_receiver.ir_cron_process_received")._trigger()
        return {
            "status": 200,
            "body": signed,
            "verdict": values["receipt_state"],
            "reason_code": code,
            "internal_reason": reason,
        }

    def _build_arecf(self, code):
        """R15: the signed ARECF; it must validate against the shipped XSD."""
        self.ensure_one()
        detail = {
            "Version": "1.0",
            "RNCEmisor": self.supplier_rnc,
            "RNCComprador": self.company_id._l10n_do_ecf_rnc(),
            "eNCF": self.encf,
            "Estado": "1" if code else "0",
            "CodigoMotivoNoRecibido": code,
            "FechaHoraAcuseRecibo": self._now_dominican(),
        }
        root = xmltools.build_document("ARECF", {"DetalleAcusedeRecibo": detail})
        errors = xmltools.validate(root, "ARECF")
        if errors:
            raise UserError(self.env._("The receipt is not valid: %s", errors[0]))
        signed, _value = self.env["l10n_do_ecf.client"]._sign_xml(self.company_id, root)
        return signed

    def _initial_dgii_values(self):
        """R32: certification has no status service; elsewhere the first check
        is in one minute."""
        if self.environment == "certecf":
            return {"dgii_state": "not_checkable", "dgii_next_check_at": False}
        return {
            "dgii_state": "pending",
            # One minute after receipt, not after signing the ARECF: a second
            # read of the clock can land in the next second.
            "dgii_next_check_at": (self.received_at or fields.Datetime.now())
            + timedelta(minutes=1),
        }

    # ------------------------------------------------------------------
    # Scheduled processing (R18)
    # ------------------------------------------------------------------

    def _try_lock(self):
        """Lock the record's row, or return False when another transaction has
        it (the cron and a button must not process one record at once)."""
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute(
            SQL(
                "SELECT id FROM l10n_do_ecf_received WHERE id = %s"
                " FOR UPDATE SKIP LOCKED",
                self.id,
            )
        )
        if not self.env.cr.fetchone():
            return False
        self.invalidate_recordset()
        return True

    def _each_isolated(self, method):
        """Run `method` on each record, locked and in a savepoint of its own; in
        a cron run, commit after each record."""
        in_cron = bool(self.env.context.get("ir_cron_progress_id"))
        for record in self:
            if not record._try_lock():
                continue
            try:
                with self.env.cr.savepoint():
                    getattr(record, method)()
            except Exception:
                _logger.exception("Received e-CF %s: %s failed", record.encf, method)
            if in_cron:
                self.env["ir.cron"]._commit_progress(1)

    @api.model
    def _cron_process(self):
        """R18: bills, DGII status checks and approval sends, after the answer."""
        now = fields.Datetime.now()
        to_bill = self.search(
            [
                ("receipt_state", "=", "received"),
                ("bill_state", "=", "none"),
                ("bill_attempted", "=", False),
            ],
            order="id",
        )
        to_bill._each_isolated("_create_bill_isolated")
        due = self.search(
            [
                ("dgii_state", "=", "pending"),
                ("dgii_next_check_at", "!=", False),
                ("dgii_next_check_at", "<=", now),
            ],
            order="dgii_next_check_at, id",
        )
        due.filtered(lambda r: not r.company_id.l10n_do_ecf_offline)._each_isolated(
            "_check_dgii_status"
        )
        self._cron_send_approvals(now)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_check_dgii_status(self):
        """R32: one more check, at any time."""
        for record in self.sudo():
            if record.receipt_state != "received":
                continue
            record._check_dgii_status(manual=True)

    def action_create_supplier(self):
        """R35: a company partner from the document's issuer data, set on the
        bill; never done automatically."""
        self.ensure_one()
        root = self._xml_root()
        partner = self.env["res.partner"].create(
            {
                "name": text(root, "Encabezado/Emisor/RazonSocialEmisor")
                or self.supplier_rnc,
                "is_company": True,
                "vat": self.supplier_rnc,
                "country_id": self.env.ref("base.do").id,
                "street": text(root, "Encabezado/Emisor/DireccionEmisor") or False,
                "email": text(root, "Encabezado/Emisor/CorreoEmisor") or False,
                "website": text(root, "Encabezado/Emisor/WebSite") or False,
            }
        )
        bill = self.bill_id
        if bill and bill.state == "draft":
            bill.partner_id = partner
        self.reason_ids.filtered(
            lambda r: r.is_open
            and r.code in ("supplier_not_found", "supplier_ambiguous")
        )._close()
        return {
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": partner.id,
            "view_mode": "form",
        }

    def _check_mismatch_manager(self):
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an accounting manager can clear a DGII mismatch.")
            )

    def action_clear_dgii_mismatch(self):
        """R31: the "Clear DGII mismatch" form (accounting managers only)."""
        self.ensure_one()
        self._check_mismatch_manager()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Clear DGII mismatch"),
            "res_model": "l10n_do_ecf.received.mismatch.clear",
            "view_mode": "form",
            "target": "new",
            "context": {"default_received_id": self.id},
        }

    def _clear_dgii_mismatch(self, reason):
        """R31, R60: an accounting manager closes the open DGII data mismatch
        with a written reason (1-500 characters); the reason, the user, the time
        and the mismatched values go to the bill's chatter and stay on the
        reason line."""
        self.ensure_one()
        self._check_mismatch_manager()
        reason = (reason or "").strip()
        if not 1 <= len(reason) <= MISMATCH_REASON_MAX:
            raise ValidationError(
                self.env._(
                    "Clearing a DGII mismatch needs a reason of 1 to %s characters.",
                    MISMATCH_REASON_MAX,
                )
            )
        mismatches = self.reason_ids.filtered(
            lambda r: r.is_open and r.code == "dgii_data_mismatch"
        )
        if not mismatches:
            raise UserError(self.env._("This e-CF has no open DGII mismatch."))
        now = fields.Datetime.now()
        mismatches.sudo().write(
            {
                "is_open": False,
                "closed_by_id": self.env.user.id,
                "closed_at": now,
                "clear_reason": reason,
            }
        )
        body = self.env._(
            "DGII mismatch cleared by %(user)s on %(time)s. Reason: %(reason)s. "
            "Values: %(values)s",
            user=self.env.user.name,
            time=fields.Datetime.to_string(now),
            reason=reason,
            values=" ".join(mismatches.mapped("message")),
        )
        for target in self.bill_id or self:
            target.sudo()._message_log(body=body)
        return True

    def action_open_bill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.bill_id.id,
            "view_mode": "form",
        }

    def _dgii_accepted(self):
        self.ensure_one()
        return self.dgii_state in DGII_ACCEPTED
