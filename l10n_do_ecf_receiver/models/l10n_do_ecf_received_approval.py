"""Commercial approval or rejection of a received e-CF (ACECF, spec R53-R56)."""

import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_ecf.const import INBOUND_PATH_APPROVAL
from odoo.addons.l10n_do_ecf.models.l10n_do_ecf_client import (
    DgiiError,
    extract_message,
    parse_messages,
)
from odoo.addons.l10n_do_ecf.models.l10n_do_ecf_document import backoff_minutes
from odoo.addons.l10n_do_ecf.tools import xmltools

from ..const import (
    APPROVAL_DECISIONS,
    APPROVAL_RETRY_HOURS,
    DGII_ACCEPTED,
    DGII_APPROVAL_STATES,
    SUPPLIER_STATES,
)

_logger = logging.getLogger(__name__)

DGII_APPROVAL_PATH = "aprobacioncomercial/api/aprobacioncomercial"
MAX_REASON = 250


class L10nDoEcfReceived(models.Model):
    _inherit = "l10n_do_ecf.received"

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

    # ------------------------------------------------------------------
    # Decision (R53, R54, R56)
    # ------------------------------------------------------------------

    def action_approve(self):
        for record in self:
            record._decide("approved")

    def action_reject(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reject commercially"),
            "res_model": "l10n_do_ecf.received.reject",
            "view_mode": "form",
            "target": "new",
            "context": {"default_received_id": self.id},
        }

    def _decide(self, decision, reason=None):
        self.ensure_one()
        if not self.can_decide:
            raise UserError(
                self.env._(
                    "e-CF %s cannot be approved or rejected: it must be received, "
                    "accepted by DGII, from the current environment, and not "
                    "decided yet.",
                    self.encf,
                )
            )
        reason = (reason or "").strip()
        if decision == "rejected" and not 1 <= len(reason) <= MAX_REASON:
            raise UserError(
                self.env._("The rejection reason must have 1 to 250 characters.")
            )
        record = self.sudo()
        signed = record._build_acecf(decision, reason)
        filename = f"{record.company_id._l10n_do_ecf_rnc()}{record.encf}.xml"
        record._attach(filename, signed, "acecf_attachment_id")
        record.write(
            {
                "approval_decision": decision,
                "approval_reason": reason or False,
                "approval_decided_at": fields.Datetime.now(),
                "approval_decided_by_id": self.env.user.id,
                "supplier_state": "to_send",
                "supplier_count": 0,
                "supplier_first_at": False,
                "supplier_next_at": False,
                "dgii_approval_state": "to_send",
                "dgii_approval_count": 0,
                "dgii_approval_first_at": False,
                "dgii_approval_next_at": False,
                "approval_needs_review": False,
            }
        )
        if record.bill_id:
            if decision == "rejected":
                body = self.env._(
                    "e-CF %(encf)s was rejected commercially (%(reason)s). The "
                    "supplier is expected to cancel it with a credit note.",
                    encf=record.encf,
                    reason=reason,
                )
            else:
                body = self.env._("e-CF %s was approved commercially.", record.encf)
            record.bill_id._message_log(body=body)
        record._send_approval_after_commit()
        return True

    def _build_acecf(self, decision, reason):
        """R54: the signed ACECF, valid against the shipped (patched) XSD."""
        self.ensure_one()
        detail = {
            "Version": "1.0",
            "RNCEmisor": self.supplier_rnc,
            "eNCF": self.encf,
            "FechaEmision": self.issue_date_text,
            "MontoTotal": self.total_text,
            "RNCComprador": self.company_id._l10n_do_ecf_rnc(),
            "Estado": "1" if decision == "approved" else "2",
            "DetalleMotivoRechazo": reason if decision == "rejected" else None,
            "FechaHoraAprobacionComercial": self._now_dominican(),
        }
        root = xmltools.build_document("ACECF", {"DetalleAprobacionComercial": detail})
        errors = xmltools.validate(root, "ACECF")
        if errors:
            raise UserError(self.env._("The ACECF is not valid: %s", errors[0]))
        signed, _value = self.env["l10n_do_ecf.client"]._sign_xml(
            self.company_id, root
        )
        return signed

    def action_reset_decision(self):
        """R56: a decision can be changed only while no send has succeeded and
        none is still pending."""
        for record in self.sudo():
            if record.supplier_state in ("to_send", "sent") or (
                record.dgii_approval_state in ("to_send", "registered")
            ):
                raise UserError(
                    self.env._(
                        "The decision on e-CF %s was sent or is being sent; it "
                        "cannot be changed.",
                        record.encf,
                    )
                )
            record.write(
                {
                    "approval_decision": False,
                    "approval_reason": False,
                    "acecf_attachment_id": False,
                    "supplier_state": False,
                    "dgii_approval_state": False,
                    "approval_needs_review": False,
                }
            )

    # ------------------------------------------------------------------
    # Sending (R55)
    # ------------------------------------------------------------------

    def _send_approval_after_commit(self):
        """Send once the decision is committed, each record in a transaction of
        its own; the scheduled action retries what is left."""
        record_ids = tuple(self.ids)
        registry = self.env.registry
        model = self._name

        def send():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    env[model].browse(record_ids).exists()._each_isolated(
                        "_send_approval"
                    )
            except Exception:
                _logger.exception("ACECF of received e-CF %s: sending failed", record_ids)

        send.l10n_do_ecf_send = True  # lets the tests find this callback
        self.env.cr.postcommit.add(send)
        self.env.ref("l10n_do_ecf_receiver.ir_cron_process_received")._trigger()

    @api.model
    def _cron_send_approvals(self, now):
        due = self.search(
            [
                "|",
                "&",
                ("supplier_state", "=", "to_send"),
                "|",
                ("supplier_next_at", "=", False),
                ("supplier_next_at", "<=", now),
                "&",
                ("dgii_approval_state", "=", "to_send"),
                "|",
                ("dgii_approval_next_at", "=", False),
                ("dgii_approval_next_at", "<=", now),
            ],
            order="id",
        )
        due.filtered(
            lambda r: not r.company_id.l10n_do_ecf_offline
        )._each_isolated("_send_approval")

    def _send_approval(self):
        self.ensure_one()
        now = fields.Datetime.now()
        if self.supplier_state == "to_send" and (
            not self.supplier_next_at or self.supplier_next_at <= now
        ):
            self._send_to_supplier(now)
        if self.dgii_approval_state == "to_send" and (
            not self.dgii_approval_next_at or self.dgii_approval_next_at <= now
        ):
            self._send_approval_to_dgii(now)

    def _acecf_files(self):
        attachment = self.acecf_attachment_id.sudo()
        return {"xml": (attachment.name, attachment.raw, "text/xml")}

    def _send_to_supplier(self, now):
        """R55.1: to the supplier's approval service, found in DGII's directory."""
        company = self.company_id
        client = self.env["l10n_do_ecf.client"]
        if self.environment == "certecf":
            # DGII publishes no directory in certification.
            self.write({"supplier_state": "not_listed"})
            return
        try:
            entry = self.env["l10n_do_ecf.directory"]._lookup(
                company, self.environment, self.supplier_rnc
            )
            if not entry.listed or not entry.url_approval:
                self.write({"supplier_state": "not_listed"})
                return
            url = client._join_url(entry.url_approval, INBOUND_PATH_APPROVAL)
            auth = client._buyer_auth(entry.url_auth)
            if auth:
                response = client._call(
                    company,
                    "POST",
                    url,
                    files=self._acecf_files(),
                    environment=self.environment,
                    auth=auth,
                )
            else:
                response = client._http(
                    company, self.environment, "POST", url, files=self._acecf_files()
                )
        except DgiiError as error:
            self._approval_retry("supplier", error.message, now)
            return
        body = response.content.decode("utf-8", "replace")[:4000]
        if response.status_code == 200:
            self.write({"supplier_state": "sent", "supplier_answer": body or False})
        elif response.status_code == 400:
            self.write({"supplier_state": "refused", "supplier_answer": body})
        else:
            self._approval_retry(
                "supplier",
                self.env._(
                    "The supplier answered HTTP %(status)s: %(text)s",
                    status=response.status_code,
                    text=extract_message(response.content),
                ),
                now,
            )

    def _send_approval_to_dgii(self, now):
        """R55.2: the copy to DGII."""
        company = self.company_id
        url = company._l10n_do_ecf_dgii_url(
            DGII_APPROVAL_PATH, environment=self.environment
        )
        try:
            response = self.env["l10n_do_ecf.client"]._call(
                company,
                "POST",
                url,
                files=self._acecf_files(),
                environment=self.environment,
            )
        except DgiiError as error:
            self._approval_retry("dgii", error.message, now)
            return
        body = response.content.decode("utf-8", "replace")[:4000]
        try:
            data = response.json()
        except ValueError:
            data = None
        code = (
            str(data.get("codigo", "")).strip().lstrip("0")
            if isinstance(data, dict)
            else ""
        )
        if code == "1":
            self.write({"dgii_approval_state": "registered", "dgii_approval_answer": body})
        elif code == "2":
            messages = "\n".join(parse_messages(data)) or body
            self.write({"dgii_approval_state": "refused", "dgii_approval_answer": messages})
        else:
            self._approval_retry(
                "dgii",
                self.env._("Unexpected answer: %s", extract_message(response.content)),
                now,
            )

    def _approval_retry(self, target, message, now):
        """R55: retried with the issuer's R51 back-off, flagged for review after
        72 hours."""
        prefix = "supplier" if target == "supplier" else "dgii_approval"
        count = self[f"{prefix}_count"] + 1
        first = self[f"{prefix}_first_at"] or now
        values = {
            f"{prefix}_count": count,
            f"{prefix}_first_at": first,
            f"{prefix}_answer": message,
        }
        if now - first >= timedelta(hours=APPROVAL_RETRY_HOURS):
            values.update(
                {
                    f"{prefix}_state": "failed",
                    f"{prefix}_next_at": False,
                    "approval_needs_review": True,
                }
            )
            self.write(values)
            self._schedule_review(
                self.env._(
                    "The commercial decision on e-CF %(encf)s could not be "
                    "delivered within 72 hours: %(message)s",
                    encf=self.encf,
                    message=message,
                )
            )
            return
        values[f"{prefix}_next_at"] = now + timedelta(
            minutes=backoff_minutes(count - 1)
        )
        self.write(values)
