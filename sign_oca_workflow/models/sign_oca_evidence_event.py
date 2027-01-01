# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .evidence_format import (
    GENESIS,
    USER_AGENT_MAX,
    canonical_json,
    chain_hash,
    data_json,
)
from .internal import internal, is_internal

EVENT_TYPES = [
    ("sent", "Sent"),
    ("invited", "Invited"),
    ("reminded", "Reminded"),
    ("viewed", "Viewed"),
    ("consent_accepted", "Consent accepted"),
    ("otp_sent", "Code sent"),
    ("otp_verified", "Code verified"),
    ("otp_failed", "Wrong code"),
    ("otp_delivery_failed", "Code not delivered"),
    ("otp_blocked", "Verification blocked"),
    ("otp_unblocked", "Verification unblocked"),
    ("otp_channel_changed", "Code channel changed"),
    ("signed", "Signed"),
    ("refused", "Refused"),
    ("replaced", "Signer replaced"),
    ("expiry_changed", "Expiry date changed"),
    ("expired", "Expired"),
    ("cancelled", "Cancelled"),
    ("integrity_failure", "Document changed outside the process"),
    ("completed", "Completed"),
    ("certificate_issued", "Certificate issued"),
    ("downloaded", "Downloaded"),
    ("source_updated", "Source record updated"),
]


class SignOcaEvidenceEvent(models.Model):
    """R73-R76: one entry of a request's evidence record, chained by hashes.

    Created only by this module's code; no group may write or delete events. They
    go only with their request (R114).
    """

    _name = "sign.oca.evidence.event"
    _description = "Evidence event of a signature request"
    _order = "request_id, seq"
    _log_access = False

    request_id = fields.Many2one(
        "sign.oca.request",
        required=True,
        readonly=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True)
    seq = fields.Integer(string="Number", required=True, readonly=True)
    type = fields.Selection(EVENT_TYPES, required=True, readonly=True)
    at = fields.Datetime(string="Time (UTC)", required=True, readonly=True)
    signer_id = fields.Many2one(
        "sign.oca.request.signer",
        string="Signer record",
        readonly=True,
        ondelete="set null",
    )
    signer_key = fields.Char(string="Signer", readonly=True)
    actor = fields.Char(readonly=True)
    ip = fields.Char(string="IP address", readonly=True)
    user_agent = fields.Char(string="Browser", readonly=True)
    doc_sha256 = fields.Char(string="Document SHA-256", readonly=True)
    data = fields.Text(readonly=True)
    prev_hash = fields.Char(string="Previous hash", readonly=True)
    hash = fields.Char(readonly=True)

    _seq_unique = models.Constraint(
        "UNIQUE(request_id, seq)",
        "Each event number appears once per request.",
    )

    # Access: events are written only through _sign_workflow_append -------------
    @api.model_create_multi
    def create(self, vals_list):
        if not is_internal(self):
            raise AccessError(self.env._("Evidence events cannot be created by hand."))
        return super().create(vals_list)

    def write(self, vals):
        if self:
            raise AccessError(self.env._("Evidence events cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise AccessError(self.env._("Evidence events cannot be deleted."))

    # Canonical form --------------------------------------------------------------
    def _canonical_values(self):
        self.ensure_one()
        return {
            "seq": self.seq,
            "type": self.type,
            "at": self.at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "request": self.request_id.workflow_ref or "",
            "signer": self.signer_key or None,
            "actor": self.actor or "",
            "ip": self.ip or "",
            "user_agent": self.user_agent or "",
            "doc_sha256": self.doc_sha256 or None,
            "data": json.loads(self.data or "{}"),
        }

    def _canonical_json(self):
        return canonical_json(self._canonical_values())

    @api.model
    def _sign_workflow_append(
        self,
        request,
        event_type,
        signer=None,
        data=None,
        actor=None,
        ip=None,
        user_agent=None,
        doc_sha256=False,
    ):
        """R76: append an event under the request's row lock, with no gap."""
        request._sign_workflow_lock()
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT seq, hash FROM sign_oca_evidence_event WHERE request_id = %s "
            "ORDER BY seq DESC LIMIT 1",
            [request.id],
        )
        row = self.env.cr.fetchone()
        seq, prev_hash = (row[0] + 1, row[1]) if row else (1, GENESIS)
        at = fields.Datetime.now().replace(microsecond=0)
        values = {
            "request_id": request.id,
            "seq": seq,
            "type": event_type,
            "at": at,
            "signer_id": signer.id if signer else False,
            "signer_key": signer.workflow_key if signer else False,
            "actor": actor or "system",
            "ip": ip or "",
            "user_agent": (user_agent or "")[:USER_AGENT_MAX],
            "doc_sha256": doc_sha256 or False,
            "data": data_json(data),
            "prev_hash": prev_hash,
        }
        canonical = canonical_json(
            {
                "seq": seq,
                "type": event_type,
                "at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "request": request.workflow_ref or "",
                "signer": values["signer_key"] or None,
                "actor": values["actor"],
                "ip": values["ip"],
                "user_agent": values["user_agent"],
                "doc_sha256": values["doc_sha256"] or None,
                "data": json.loads(values["data"]),
            }
        )
        values["hash"] = chain_hash(prev_hash, canonical)
        return internal(self.sudo()).create([values])

    @api.model
    def _sign_workflow_check(self, request):
        """R77: recompute the chain; return (True, count, last hash) or (False,
        first event number that does not match, None)."""
        events = self.sudo().search([("request_id", "=", request.id)], order="seq")
        previous = GENESIS
        for expected_seq, event in enumerate(events, 1):
            if (
                event.seq != expected_seq
                or event.prev_hash != previous
                or event.hash != chain_hash(previous, event._canonical_json())
            ):
                return False, expected_seq, None
            previous = event.hash
        return True, len(events), previous if events else GENESIS
