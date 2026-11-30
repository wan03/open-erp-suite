"""Buyer responses whose signer is not trusted for the buyer (spec R70a).

A valid XML signature only proves that some key signed. An ACECF or ARECF changes the
e-CF's approval or delivery state at once only when its certificate is trusted for the
buyer (R70a.1): the certificate's SHA-256 fingerprint is on the buyer partner's list,
or it names the buyer's RNC (R70a.9) and chains to a trusted certification-authority
root of the e-CF's company (`l10n_do_ecf.trusted.root`); either way valid at the
signing and the receipt time (R70a.4), with a signing key usage (R70a.5). Any other
validly signed response waits here, in `pending_review`, until a user accepts or
rejects it; accepting may pin the certificate on the buyer.
"""

import base64
import json
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools import xmldsig

_logger = logging.getLogger(__name__)

REVIEW_STATES = [
    ("pending_review", "Waiting for review"),
    ("accepted", "Accepted"),
    ("rejected", "Rejected"),
]
RESPONSE_KINDS = [
    ("acecf", "Commercial approval (ACECF)"),
    ("arecf", "Receipt (ARECF)"),
]
REVIEW_GROUP = "account.group_account_manager"
# specs/l10n_do_ecf_revocation.md RV17: how old a held response may be for the
# automatic re-check.
RECHECK_DAYS = 30


class L10nDoEcfTrustedCertificate(models.Model):
    """R70a: certificates trusted to answer for a buyer, by SHA-256 fingerprint."""

    _name = "l10n_do_ecf.trusted.certificate"
    _description = "Certificate trusted for a buyer's e-CF responses"
    _order = "partner_id, id"

    partner_id = fields.Many2one(
        "res.partner", required=True, index=True, ondelete="cascade"
    )
    fingerprint = fields.Char(
        string="SHA-256 fingerprint",
        required=True,
        help="Upper-case hexadecimal SHA-256 of the certificate (DER), no separators.",
    )
    subject = fields.Char(string="Certificate subject")
    serial_number = fields.Char(string="Subject serialNumber")

    _unique_partner_fingerprint = models.Constraint(
        "UNIQUE(partner_id, fingerprint)",
        "This certificate is already trusted for this partner.",
    )

    @api.model
    def _normalize(self, fingerprint):
        return "".join(
            ch for ch in (fingerprint or "").upper() if ch in "0123456789ABCDEF"
        )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["fingerprint"] = self._normalize(vals.get("fingerprint"))
        return super().create(vals_list)

    def write(self, vals):
        if "fingerprint" in vals:
            vals["fingerprint"] = self._normalize(vals["fingerprint"])
        return super().write(vals)


class L10nDoEcfResponse(models.Model):
    """R70a: a validly signed ACECF or ARECF whose signer is not trusted."""

    _name = "l10n_do_ecf.response"
    _description = "Buyer response waiting for review"
    _order = "id desc"
    _check_company_auto = True

    document_id = fields.Many2one(
        "l10n_do_ecf.document",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    move_id = fields.Many2one(related="document_id.move_id", store=True)
    company_id = fields.Many2one(related="document_id.company_id", store=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Buyer",
        compute="_compute_partner_id",
        store=True,
    )
    encf = fields.Char(related="document_id.encf", string="e-NCF")
    kind = fields.Selection(RESPONSE_KINDS, required=True, readonly=True)
    state = fields.Selection(
        REVIEW_STATES, required=True, default="pending_review", readonly=True
    )
    attachment_id = fields.Many2one("ir.attachment", readonly=True)
    signer_subject = fields.Char(readonly=True)
    signer_serial = fields.Char(string="Signer serialNumber", readonly=True)
    signer_fingerprint = fields.Char(string="Signer SHA-256", readonly=True)
    estado = fields.Char(readonly=True)
    reason = fields.Char(readonly=True)
    values_json = fields.Text(readonly=True)
    received_at = fields.Datetime(default=fields.Datetime.now, readonly=True)
    reviewed_by_id = fields.Many2one("res.users", readonly=True)
    reviewed_at = fields.Datetime(readonly=True)
    signer_trusted = fields.Boolean(
        compute="_compute_signer_trusted",
        help="The signer is now on the buyer's list of trusted certificates.",
    )
    # specs/l10n_do_ecf_revocation.md (Data): what RV14 and RV17 need.
    signed_at = fields.Datetime(string="Signing time", readonly=True)
    snapshot_document_state = fields.Char(string="e-CF state when held", readonly=True)
    snapshot_state = fields.Char(
        string="Approval or delivery state when held", readonly=True
    )
    revocation_result_ids = fields.One2many(
        "l10n_do_ecf.revocation.result",
        "response_id",
        string="Revocation results",
        readonly=True,
    )
    auto_accepted = fields.Boolean(
        string="Accepted automatically",
        readonly=True,
        help="Accepted automatically after the revocation check.",
    )
    auto_accepted_at = fields.Datetime(
        string="Accepted automatically at", readonly=True
    )
    revocation_note = fields.Char(readonly=True)
    activity_id = fields.Many2one("mail.activity", readonly=True, ondelete="set null")

    @api.depends("move_id.commercial_partner_id")
    def _compute_partner_id(self):
        for response in self:
            response.partner_id = response.move_id.commercial_partner_id

    @api.depends(
        "signer_fingerprint",
        "partner_id.l10n_do_ecf_trusted_certificate_ids.fingerprint",
    )
    def _compute_signer_trusted(self):
        for response in self:
            response.signer_trusted = bool(
                response.partner_id.l10n_do_ecf_trusted_certificate_ids.filtered(
                    lambda t, fp=response.signer_fingerprint: t.fingerprint == fp
                )
            )

    @api.depends("encf", "kind", "state")
    def _compute_display_name(self):
        kinds = dict(self._fields["kind"]._description_selection(self.env))
        for response in self:
            response.display_name = f"{kinds.get(response.kind, '')} {response.encf}"

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R76: buyer responses are kept with the e-CF."""
        raise UserError(
            self.env._("Buyer responses are kept with the e-CF and cannot be deleted.")
        )

    def _values(self):
        self.ensure_one()
        return json.loads(self.values_json or "{}")

    def _data(self):
        self.ensure_one()
        return base64.b64decode(self.attachment_id.sudo().datas or b"")

    def _check_reviewer(self):
        if not self.env.user.has_group(REVIEW_GROUP):
            raise AccessError(
                self.env._("Only accounting managers review buyer responses.")
            )
        for response in self:
            if response.state != "pending_review":
                raise UserError(
                    self.env._("%s was already reviewed.", response.display_name)
                )

    def _close(self, state):
        self.sudo().write(
            {
                "state": state,
                "reviewed_by_id": self.env.uid,
                "reviewed_at": fields.Datetime.now(),
            }
        )
        moves = self.move_id.filtered(
            lambda move: not move.l10n_do_ecf_response_ids.filtered(
                lambda r: r.state == "pending_review"
            )
        )
        moves.activity_ids.filtered(
            lambda a: a.summary == self.env._("Buyer response to review")
        ).action_feedback(
            feedback=self.env._(
                "Reviewed: %s",
                dict(self._fields["state"]._description_selection(self.env))[state],
            )
        )

    def action_accept(self):
        """R70a: accept the response; its Estado is applied to the e-CF."""
        self._check_reviewer()
        for response in self:
            document = response.document_id
            if response.kind == "acecf":
                document._apply_acecf(response._data(), response._values())
            else:
                document._apply_arecf_values(response._values())
            response.move_id._message_log(
                body=self.env._(
                    "Response %(response)s accepted on review; signer %(subject)s "
                    "(SHA-256 %(fingerprint)s).",
                    response=response.display_name,
                    subject=response.signer_subject,
                    fingerprint=response.signer_fingerprint,
                )
            )
            response._close("accepted")
        return True

    def action_accept_and_trust(self):
        """R70a: accept, and trust the signer's certificate for this buyer."""
        self._check_reviewer()
        for response in self:
            response._trust_signer()
        return self.action_accept()

    def action_reject(self):
        """R70a: reject the response; the e-CF's states do not change, except
        that an unverified receipt becomes a delivery error (our design)."""
        self._check_reviewer()
        for response in self:
            document = response.document_id
            if (
                response.kind == "arecf"
                and document.delivery_state == "received_unverified"
            ):
                document.sudo().write(
                    {
                        "delivery_state": "delivery_error",
                        "delivery_reason": self.env._(
                            "The receipt was rejected on review."
                        ),
                    }
                )
            response.move_id._message_log(
                body=self.env._(
                    "Response %s rejected on review.", response.display_name
                )
            )
            response._close("rejected")
        return True

    def _trust_signer(self):
        self.ensure_one()
        partner = self.partner_id
        if not partner or not self.signer_fingerprint:
            raise UserError(self.env._("The response has no buyer or no certificate."))
        if not self.signer_trusted:
            self.env["l10n_do_ecf.trusted.certificate"].sudo().create(
                {
                    "partner_id": partner.id,
                    "fingerprint": self.signer_fingerprint,
                    "subject": self.signer_subject,
                    "serial_number": self.signer_serial,
                }
            )

    # ------------------------------------------------------------------
    # Revocation checks (specs/l10n_do_ecf_revocation.md RV14, RV17)
    # ------------------------------------------------------------------

    def _revocation_eligible(self, now):
        """RV17: held only because of missing or stale lists, received at most
        30 days before `now`, and still waiting for review."""
        self.ensure_one()
        results = self.revocation_result_ids.mapped("result")
        return bool(
            self.state == "pending_review"
            and results
            and set(results) <= {"stale", "missing"}
            and self.received_at
            and self.received_at >= now - timedelta(days=RECHECK_DAYS)
        )

    @api.model
    def _recheck_revocation(self, refreshed, commit=False):
        """RV17: after `refreshed` sources were downloaded, re-evaluate the
        eligible responses held for one of them, oldest receipt first."""
        now = fields.Datetime.now()
        lines = (
            self.env["l10n_do_ecf.revocation.result"]
            .sudo()
            .search(
                [
                    ("source_ids", "in", refreshed.ids),
                    ("response_id.state", "=", "pending_review"),
                ]
            )
        )
        responses = lines.response_id.filtered(
            lambda r: r._revocation_eligible(now)
        ).sorted(lambda r: (r.received_at, r.id))
        for response in responses:
            try:
                with self.env.cr.savepoint():
                    response._recheck_one(refreshed, now)
            except Exception:  # pylint: disable=broad-except
                _logger.exception(
                    "e-CF buyer response %s: re-check failed", response.id
                )
            if commit:
                self.env["ir.cron"]._commit_progress()

    def _signing_time(self):
        self.ensure_one()
        if self.signed_at:
            return self.signed_at
        field = (
            "FechaHoraAprobacionComercial"
            if self.kind == "acecf"
            else "FechaHoraAcuseRecibo"
        )
        return self.document_id._response_signed_at(self._values().get(field))

    def _recheck_one(self, refreshed, now):
        """RV17: read the path again from the stored XML, rerun R70a with the
        original times and the revocation check at `now`, then apply, note or
        leave the review."""
        self.ensure_one()
        try:
            root, certificate = xmldsig.verify(self._data())
        except xmldsig.SignatureError:
            return
        document = self.document_id
        outcome = document._signer_outcome(
            certificate,
            xmldsig.chain_certificates(root, certificate),
            self._signing_time(),
            self.received_at,
            at=now,
            received_after=self.received_at,
        )
        if not outcome.branch or not outcome.results:
            return  # R70a no longer trusts the signer, or there is no path
        results = outcome.results
        kinds = {result["result"] for result in results}
        if "revoked" in kinds:
            self._set_revocation_results(results)
            return
        if kinds != {"clear"}:
            return  # still stale or missing: unchanged
        if document._revocation_snapshot(self.kind) != (
            self.snapshot_document_state or "",
            self.snapshot_state or "",
        ):
            self._set_revocation_results(results)
            self.revocation_note = self.env._(
                "The revocation check now passes, but the e-CF changed since this "
                "response was held; decide it here."
            )
            return
        self._accept_after_revocation_check(results, refreshed, now)

    def _set_revocation_results(self, results):
        """RV17: the new results of the certificates that are not clear now or had
        a line before."""
        self.ensure_one()
        listed = set(self.revocation_result_ids.mapped("certificate_serial"))
        Result = self.env["l10n_do_ecf.revocation.result"]
        self.revocation_result_ids.sudo().unlink()
        Result.sudo().create(
            [
                {**Result._vals(result), "response_id": self.id}
                for result in results
                if result["result"] != "clear"
                or result["certificate_serial"] in listed
            ]
        )

    def _accept_after_revocation_check(self, results, refreshed, now):
        """RV17: apply the response as if a user had accepted it, without pinning
        its certificate."""
        self.ensure_one()
        signers = (
            self.revocation_result_ids.sudo().source_ids & refreshed
        ).mapped("signer_subject")
        self._set_revocation_results(results)
        document = self.document_id
        if self.kind == "acecf":
            document._apply_acecf(self._data(), self._values())
        else:
            document._apply_arecf_values(self._values())
        self.sudo().write(
            {
                "auto_accepted": True,
                "auto_accepted_at": now,
                "revocation_note": self.env._(
                    "Accepted automatically after the revocation check."
                ),
            }
        )
        self.move_id._message_log(
            body=self.env._(
                "%(kind)s from %(subject)s accepted automatically after the "
                "revocation check at %(time)s UTC: the revocation lists of "
                "%(signers)s were refreshed and list none of its certificates.",
                kind=self.kind.upper(),
                subject=self.signer_subject,
                time=fields.Datetime.to_string(now),
                signers=", ".join(dict.fromkeys(signers)),
            )
        )
        self._close("accepted")
        self.activity_id.exists().filtered("active").action_feedback(
            feedback=self.env._("Accepted automatically after the revocation check.")
        )
