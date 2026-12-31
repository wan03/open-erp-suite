# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Workflow signers: keys and states, the signing gate, fingerprints, what a
signer's page receives, write protection, steps, reminders, refusing and
replacing (specs/sign_oca_workflow.md B, C, D, G, H, K)."""

import logging
import uuid
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.http import request as http_request

from .evidence_format import mask_email, sha256_hex
from .internal import as_signer, internal, is_internal, verified_signer

_logger = logging.getLogger(__name__)

VIEW_WINDOW = timedelta(minutes=10)
PROTECTED_SIGNER_FIELDS = {"partner_id", "role_id", "sign_step", "request_id"}
WORKFLOW_STATES = [
    ("waiting", "Waiting"),
    ("invited", "Invited"),
    ("signed", "Signed"),
    ("refused", "Refused to sign"),
    ("replaced", "Replaced"),
]


class SignOcaRequestSigner(models.Model):
    _inherit = "sign.oca.request.signer"

    workflow_state = fields.Selection(
        WORKFLOW_STATES, string="Signer state", readonly=True, copy=False
    )
    workflow_key = fields.Char(string="Key", readonly=True, copy=False)
    invited_on = fields.Datetime(readonly=True, copy=False)
    first_viewed_on = fields.Datetime(
        string="First viewed on", readonly=True, copy=False
    )
    # Steps, reminders, refusal and replacement (R13, R24, R61, R64)
    sign_step = fields.Integer(string="Step", default=1, required=True)
    last_reminder_on = fields.Datetime(
        string="Last reminder", readonly=True, copy=False
    )
    reminders_sent = fields.Integer(readonly=True, copy=False)
    refused_on = fields.Datetime(readonly=True, copy=False)
    refusal_reason = fields.Text(
        string="Reason for refusing", readonly=True, copy=False
    )
    replaced_on = fields.Datetime(readonly=True, copy=False)
    replaced_by_id = fields.Many2one(
        "sign.oca.request.signer", string="Replaced by", readonly=True, copy=False
    )
    replaces_id = fields.Many2one("sign.oca.request.signer", readonly=True, copy=False)
    replace_reason = fields.Text(
        string="Reason for replacing", readonly=True, copy=False
    )
    sha256_before = fields.Char(string="SHA-256 before", readonly=True, copy=False)
    sha256_after = fields.Char(string="SHA-256 after", readonly=True, copy=False)
    otp_channel = fields.Selection(
        selection="_sign_workflow_channels",
        string="Verification code",
        default=lambda self: self._default_otp_channel(),
    )
    partner_email_masked = fields.Char(
        string="E-mail (masked)", compute="_compute_partner_email_masked"
    )

    # Defaults and helpers ----------------------------------------------------------
    @api.model
    def _sign_workflow_channels(self):
        """R37, R49: code channels; bridges add theirs."""
        return [("none", self.env._("No code")), ("email", self.env._("By e-mail"))]

    @api.model
    def _default_otp_channel(self):
        return self.env.company.sign_workflow_otp_channel or "email"

    @api.depends("partner_id.email")
    def _compute_partner_email_masked(self):
        for signer in self:
            signer.partner_email_masked = mask_email(signer.partner_id.email)

    _sign_workflow_step_positive = models.Constraint(
        "CHECK(sign_step >= 1)", "The step is a number from 1."
    )

    def _sign_workflow_step(self):
        """The signer's step (R13)."""
        self.ensure_one()
        return self.sign_step or 1

    def _sign_workflow_is_internal_partner(self, company=None):
        """The partner of an internal (non-share) user of the company (R37, R108)."""
        self.ensure_one()
        company = company or self.request_id.company_id or self.env.company
        users = self.partner_id.with_context(active_test=False).sudo().user_ids
        return bool(users.filtered(lambda u: not u.share and company in u.company_ids))

    def _sign_workflow_channel_label(self):
        self.ensure_one()
        labels = dict(self._fields["otp_channel"]._description_selection(self.env))
        return labels.get(self.otp_channel, self.otp_channel or "")

    def _sign_workflow_channel_unavailable(self):
        """R49, R50: an error message when the signer's channel cannot be used."""
        self.ensure_one()
        channel = self.otp_channel or "none"
        if channel == "none":
            return False
        method = getattr(self, f"_sign_workflow_channel_available_{channel}", None)
        if method is None:
            return self.env._("this channel is not installed")
        return method()

    def _sign_workflow_channel_available_email(self):
        if not self.partner_id.email:
            return self.env._("the contact has no e-mail address")
        return False

    def _sign_workflow_as_signer(self, session_digest=None):
        """The signer, marked as checked by token or own user (R97)."""
        self.ensure_one()
        return as_signer(self, session_digest)

    def _sign_workflow_caller_error(self):
        """R51 step 1, R98: the caller is this signer."""
        self.ensure_one()
        verified = verified_signer(self)
        if verified and verified.signer_id == self.id:
            return False
        user = self.env.user
        if not user._is_public() and user.partner_id == self.partner_id:
            return False
        return self._sign_workflow_texts()._("Only the signer can sign this document.")

    def _sign_workflow_session_digest(self):
        """R43, R44: SHA-256 of the session's stored id (stable across Odoo's soft
        rotation of the cookie)."""
        verified = verified_signer(self)
        if verified and verified.session_digest:
            return verified.session_digest
        if http_request and getattr(http_request, "session", None):
            sid = http_request.session.sid or ""
            return sha256_hex(sid[:42].encode()) if sid else False
        return False

    # Viewing (R31, R58) ---------------------------------------------------------------
    def _sign_workflow_on_page_open(self):
        """Hook run when the signer opens the signing page."""
        return True

    def _sign_workflow_viewed(self, digest):
        """R58: a `viewed` event at most once per 10 minutes, with the SHA-256 of
        the bytes served; the first one is the receipt time."""
        self.ensure_one()
        now = fields.Datetime.now()
        if not self.first_viewed_on:
            internal(self).write({"first_viewed_on": now})
        recent = (
            self.env["sign.oca.evidence.event"]
            .sudo()
            .search_count(
                [
                    ("request_id", "=", self.request_id.id),
                    ("signer_id", "=", self.id),
                    ("type", "=", "viewed"),
                    ("at", ">", now - VIEW_WINDOW),
                ]
            )
        )
        if not recent:
            self.request_id._sign_workflow_event(
                "viewed", signer=self, actor="signer", doc_sha256=digest
            )

    # Invitations (R16, R17) -----------------------------------------------------------
    def _sign_workflow_send_mail(self, xmlid, **context):
        """E-mail a signer from one of our templates, not linked to any chatter."""
        self.ensure_one()
        template = self.env.ref(xmlid).sudo()
        mail_id = template.with_context(**context).send_mail(
            self.id,
            email_values={"model": False, "res_id": False, "recipient_ids": []},
        )
        return self.env["mail.mail"].sudo().browse(mail_id)

    def _sign_workflow_invite(self, sign_now=False, message=""):
        """R16: invite the signer: state, time, e-mail and `invited` event."""
        self.ensure_one()
        internal(self).write(
            {"workflow_state": "invited", "invited_on": fields.Datetime.now()}
        )
        request = self.request_id
        if sign_now and self.partner_id == self.env.user.partner_id:
            request._sign_workflow_event(
                "invited", signer=self, data={"to": "", "sign_now": True}
            )
            return self.env["mail.mail"]
        mail = self._sign_workflow_send_mail(
            "sign_oca_workflow.mail_template_invitation",
            sign_workflow_message=message or "",
        )
        request._sign_workflow_event(
            "invited",
            signer=self,
            data={"to": self.partner_id.email, "message_id": mail.message_id},
        )
        return mail

    def _sign_workflow_mail_values(self):
        """Texts of the signer e-mails, in the rendering language (R17, R146)."""
        self.ensure_one()
        request = self.request_id
        company = request.company_id
        env = self.env
        document = request.name or ""
        reference = request.workflow_ref or ""
        steps = request._sign_workflow_step_count() if request.id else 1
        deadline = request.expiry_date
        message = env.context.get("sign_workflow_message") or ""
        subject = env._(
            "Document to sign: %(document)s (%(reference)s)",
            document=document,
            reference=reference,
        )
        before = []
        if env.context.get("sign_workflow_reminder"):
            # R25: the reminder is the invitation with two sentences first.
            subject = env._("Reminder: %(subject)s", subject=subject)
            before.append(env._("Your signature is still missing."))
            if deadline:
                before.append(
                    env._(
                        "The request expires on %(date)s.",
                        date=request._sign_workflow_format_date(deadline),
                    )
                )
        return {
            "subject": subject,
            "before": before,
            "intro": env._(
                "%(responsible)s, of %(company)s, asks you to sign «%(document)s».",
                responsible=request.user_id.name or "",
                company=company.name or "",
                document=document,
            ),
            "message": message,
            "step": env._(
                "Step %(step)s of %(steps)s",
                step=self._sign_workflow_step(),
                steps=steps,
            )
            if steps > 1
            else "",
            "deadline": env._(
                "Deadline: %(date)s",
                date=request._sign_workflow_format_date(deadline),
            )
            if deadline
            else "",
            "button": env._("Review and sign"),
            "url": f"{request.get_base_url()}{self.access_url}"
            if self.access_token
            else "",
            "fingerprint": env._(
                "SHA-256 fingerprint of the document sent: %(fingerprint)s",
                fingerprint=request.original_sha256 or "",
            ),
            "warning": env._(
                "This link is personal. If you did not expect this message, do not "
                "open it and tell %(company_email)s.",
                company_email=company.email or company.name or "",
            ),
            "company_email": company.email or "",
        }

    # Signing (R51-R56) ----------------------------------------------------------------
    def _sign_workflow_texts(self):
        """Environment whose `_` gives the signer-facing texts in the signers'
        language (R146), whoever calls."""
        self.ensure_one()
        return self.request_id._sign_workflow_es().env

    def _sign_workflow_turn_message(self):
        return self._sign_workflow_texts()._(
            "It is not your turn yet. We will let you know by e-mail when it is your "
            "turn to sign."
        )

    def _sign_workflow_closed_message(self):
        return self._sign_workflow_texts()._("This request can no longer be signed.")

    def _sign_workflow_state_message(self):
        """R103: what the signer's link says when they cannot act now."""
        self.ensure_one()
        request = self.request_id
        env = self._sign_workflow_texts()
        if request.state == "5_expired" or (
            request.state == "0_sent" and request._sign_workflow_is_past_expiry()
        ):
            return env._(
                "This request expired on %(date)s.",
                date=request._sign_workflow_es()._sign_workflow_format_date(
                    request.expiry_date
                ),
            )
        if request.state == "4_refused":
            return env._("This request was refused and is closed.")
        if request.state == "3_cancel":
            return env._(
                "This request was cancelled by %(company)s.",
                company=request.company_id.name,
            )
        if request.state == "0_sent" and self.signed_on:
            return env._(
                "You have signed. We will send you the signed document when "
                "everyone has signed."
            )
        return self._sign_workflow_completed_message()

    def _sign_workflow_completed_message(self):
        """R92: hook of the completion phase; until then, the closed message."""
        return self._sign_workflow_closed_message()

    def _sign_workflow_gate_consent(self):
        """R35: hook of the consent step."""
        return False

    def _sign_workflow_gate_code(self):
        """R44: hook of the code step."""
        return False

    def _sign_workflow_sign_gate(self):
        """R51: why this signer cannot sign now, or False. Only an integrity
        failure (step 6) writes anything (R56)."""
        self.ensure_one()
        request = self.request_id
        error = self._sign_workflow_caller_error()
        if error or not request.workflow_enabled:
            return error
        if not request._sign_workflow_can_act():
            return self._sign_workflow_closed_message()
        if self.workflow_state != "invited":
            if self.workflow_state == "waiting":
                return self._sign_workflow_turn_message()
            return self._sign_workflow_closed_message()
        error = self._sign_workflow_gate_consent() or self._sign_workflow_gate_code()
        if error:
            return error
        return self._sign_workflow_integrity_gate()

    def _sign_workflow_integrity_gate(self):
        """R56: the stored PDF must be the one last fingerprinted."""
        request = self.request_id
        found = request._sign_workflow_data_sha256()
        if found == request.current_sha256:
            return False
        request._sign_workflow_integrity_failure(found)
        return self._sign_workflow_texts()._(
            "The document changed after it was sent and cannot be signed. We told "
            "%(company)s.",
            company=request.company_id.name,
        )

    def action_sign(self, items, access_token=False, latitude=False, longitude=False):
        self.ensure_one()
        request = self.request_id
        if not request.workflow_enabled:
            error = self._sign_workflow_caller_error()
            if error:
                raise ValidationError(error)
            return super().action_sign(
                items,
                access_token=access_token,
                latitude=latitude,
                longitude=longitude,
            )
        # R54: lock the row before reading the PDF, then read it again.
        request._sign_workflow_lock()
        request.invalidate_recordset()
        self.invalidate_recordset()
        error = self._sign_workflow_sign_gate()
        if error:
            raise ValidationError(error)
        before = request._sign_workflow_data_sha256()
        if not request.ask_location:
            latitude = longitude = False
        result = super(SignOcaRequestSigner, internal(self)).action_sign(
            items,
            access_token=access_token,
            latitude=latitude,
            longitude=longitude,
        )
        after = request._sign_workflow_data_sha256()
        internal(request).write({"current_sha256": after})
        internal(self).write(
            {"sha256_before": before, "sha256_after": after, "workflow_state": "signed"}
        )
        request._sign_workflow_event(
            "signed",
            signer=self,
            actor="signer",
            data=self._sign_workflow_signed_data(before, after, latitude, longitude),
        )
        request._sign_workflow_note(
            self._sign_workflow_texts()._("%(name)s signed.", name=self.partner_id.name)
        )
        self._sign_workflow_after_sign()
        return result

    def _sign_workflow_signed_data(self, before, after, latitude, longitude):
        """R54: fingerprints, time and the SHA-256 of each value, not the value."""
        fields_data = []
        for key, item in sorted(
            (self.request_id.signatory_data or {}).items(), key=lambda kv: int(kv[0])
        ):
            if item.get("role_id") != self.role_id.id:
                continue
            value = item.get("value")
            fields_data.append(
                {
                    "item": int(key),
                    "name": item.get("name") or "",
                    "type": item.get("field_type") or "",
                    "value_sha256": sha256_hex(str(value).encode())
                    if value not in (False, None, "")
                    else None,
                }
            )
        data = {
            "sha256_before": before,
            "sha256_after": after,
            "signed_on": fields.Datetime.to_string(self.signed_on),
            "fields": fields_data,
        }
        if (
            self.request_id.ask_location
            and self.request_id.company_id.sign_workflow_technical_data
            == "ip_browser_location"
            and (latitude or longitude)
        ):
            data["location"] = {"latitude": latitude, "longitude": longitude}
        return data

    def _sign_workflow_after_sign(self):
        """R18, R85: open the next step, or complete the request."""
        request = self.request_id
        if request.state == "2_signed":
            request._sign_workflow_complete()
        else:
            request._sign_workflow_open_next_step()

    # Reminders and resending (R24-R26) ------------------------------------------------
    @api.model
    def _sign_workflow_send_reminders(self):
        """R24: invited signers who have not signed, past their interval and under
        the limit, of sent requests that have not expired."""
        now = fields.Datetime.now()
        signers = self.search(
            [
                ("workflow_state", "=", "invited"),
                ("signed_on", "=", False),
                ("request_id.workflow_enabled", "=", True),
                ("request_id.state", "=", "0_sent"),
                ("request_id.reminder_interval_days", ">", 0),
            ]
        )
        for signer in signers:
            request = signer.request_id
            if request._sign_workflow_is_past_expiry():
                continue
            if signer.reminders_sent >= request.reminder_limit:
                continue
            last = max(d for d in (signer.invited_on, signer.last_reminder_on) if d)
            if now >= last + timedelta(days=request.reminder_interval_days):
                signer._sign_workflow_remind()
        return True

    def _sign_workflow_remind(self):
        """R25: the reminder e-mail, counted and recorded."""
        self.ensure_one()
        mail = self._sign_workflow_send_mail(
            "sign_oca_workflow.mail_template_reminder", sign_workflow_reminder=True
        )
        internal(self).write(
            {
                "last_reminder_on": fields.Datetime.now(),
                "reminders_sent": self.reminders_sent + 1,
            }
        )
        self.request_id._sign_workflow_event(
            "reminded",
            signer=self,
            data={
                "to": mask_email(self.partner_id.email),
                "message_id": mail.message_id,
            },
        )
        return mail

    def action_sign_workflow_resend(self):
        """R26: «Reenviar invitación», at once and past the limit."""
        self.ensure_one()
        request = self.request_id
        request._sign_workflow_check_manage()
        if (
            not request.workflow_enabled
            or not request._sign_workflow_can_act()
            or self.workflow_state != "invited"
            or self.signed_on
        ):
            raise UserError(
                self.env._(
                    "The invitation can only be sent again to an invited signer "
                    "who has not signed."
                )
            )
        self._sign_workflow_remind()
        return True

    # Refusing (R61) -------------------------------------------------------------------
    def _sign_workflow_refuse_gate(self):
        """R61: who may refuse now: the signer, invited, on an open request, with
        the code verified when required."""
        self.ensure_one()
        request = self.request_id
        error = self._sign_workflow_caller_error()
        if error:
            return error
        if not request.workflow_enabled or not request._sign_workflow_can_act():
            return self._sign_workflow_closed_message()
        if self.workflow_state != "invited" or self.signed_on:
            if self.workflow_state == "waiting":
                return self._sign_workflow_turn_message()
            return self._sign_workflow_closed_message()
        return self._sign_workflow_gate_code()

    def _sign_workflow_refused_message(self):
        return self._sign_workflow_texts()._(
            "You refused to sign. We told %(company)s.",
            company=self.request_id.company_id.name,
        )

    def action_sign_workflow_refuse(self, reason):
        """R61: refuse with a reason (3 to 1,000 characters); the request closes."""
        self.ensure_one()
        request = self.request_id
        request._sign_workflow_lock()
        self.invalidate_recordset()
        request.invalidate_recordset()
        error = self._sign_workflow_refuse_gate()
        if error:
            raise ValidationError(error)
        reason = (reason or "").strip()
        if not 3 <= len(reason) <= 1000:
            raise ValidationError(
                self._sign_workflow_texts()._(
                    "The reason must have between 3 and 1000 characters."
                )
            )
        now = fields.Datetime.now()
        internal(self).write(
            {"workflow_state": "refused", "refused_on": now, "refusal_reason": reason}
        )
        internal(request).write({"state": "4_refused"})
        request._sign_workflow_event(
            "refused", signer=self, actor="signer", data={"reason": reason}
        )
        request._sign_workflow_close()
        env = self._sign_workflow_texts()
        request._sign_workflow_note(
            env._(
                "%(name)s refused to sign: %(reason)s",
                name=self.partner_id.name,
                reason=reason,
            )
        )
        request._sign_workflow_notify_responsible(
            "refused", name=self.partner_id.name or "", reason=reason
        )
        request._sign_workflow_activity(
            env._("Signature refused"),
            note=env._(
                "%(name)s refused to sign: %(reason)s",
                name=self.partner_id.name,
                reason=reason,
            ),
        )
        for other in request._sign_workflow_signers().filtered(
            lambda s: s != self and s.workflow_state in ("invited", "signed")
        ):
            other._sign_workflow_send_notice("refused")
        return self._sign_workflow_refused_message()

    # Replacing (R62-R65) --------------------------------------------------------------
    def action_sign_workflow_replace(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Replace the signer"),
            "res_model": "sign.oca.workflow.replace",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_signer_id": self.id,
                "default_otp_channel": self.otp_channel,
            },
        }

    def _sign_workflow_next_key(self):
        numbers = [
            int(key[1:])
            for key in self.request_id.signer_ids.mapped("workflow_key")
            if key and key[1:].isdigit()
        ]
        return f"S{max(numbers, default=0) + 1}"

    def _sign_workflow_replace(self, partner, reason, channel=None):
        """R63, R64: a new signer takes this one's place; this one's link dies."""
        self.ensure_one()
        request = self.request_id
        request._sign_workflow_check_manage()
        env = self.env
        if not request.workflow_enabled or not request._sign_workflow_can_act():
            raise UserError(
                env._("Signers can only be replaced on a sent request that is open.")
            )
        if self.workflow_state not in ("waiting", "invited") or self.signed_on:
            raise UserError(
                env._("Only a signer who is waiting or invited can be replaced.")
            )
        reason = (reason or "").strip()
        if not reason:
            raise UserError(env._("Enter the reason for the replacement."))
        if not partner.email:
            raise UserError(
                env._("The signer %(name)s has no e-mail address.", name=partner.name)
            )
        # R63: not a contact who already signs with this role (this signer
        # included: replacing someone by themselves changes nothing).
        duplicate = request._sign_workflow_signers().filtered(
            lambda s: s.partner_id == partner and s.role_id == self.role_id
        )
        if duplicate:
            raise UserError(env._("This contact already signs with that role."))
        request._sign_workflow_lock()
        was_invited = self.workflow_state == "invited"
        new = internal(self).create(
            {
                "request_id": request.id,
                "partner_id": partner.id,
                "role_id": self.role_id.id,
                "sign_step": self.sign_step,
                "otp_channel": channel or self.otp_channel,
                "workflow_key": self._sign_workflow_next_key(),
                "workflow_state": "waiting",
                "replaces_id": self.id,
            }
        )
        new._portal_ensure_token()
        internal(self).write(
            {
                "workflow_state": "replaced",
                "replaced_on": fields.Datetime.now(),
                "replaced_by_id": new.id,
                "replace_reason": reason,
                # R64: a new random token that is never sent.
                "access_token": str(uuid.uuid4()),
            }
        )
        request._sign_workflow_event(
            "replaced",
            signer=self,
            data={
                "old": self.workflow_key,
                "new": new.workflow_key,
                "old_name": self.partner_id.name,
                "new_name": partner.name,
                "reason": reason,
                "user": env.user.name,
            },
        )
        texts = self._sign_workflow_texts()
        request._sign_workflow_note(
            texts._(
                "%(old)s replaced by %(new)s: %(reason)s",
                old=self.partner_id.name,
                new=partner.name,
                reason=reason,
            )
        )
        if was_invited:
            self._sign_workflow_send_notice("replaced")
        request._sign_workflow_open_next_step()
        return new

    # Notices to signers (R22, R61, R64, R69) ------------------------------------------
    def _sign_workflow_send_notice(self, kind, reason=""):
        """E-mail this signer one of the closing notices."""
        self.ensure_one()
        if not self.partner_id.email:
            return self.env["mail.mail"]
        return self._sign_workflow_send_mail(
            "sign_oca_workflow.mail_template_signer_notice",
            sign_workflow_notice=kind,
            sign_workflow_notice_reason=reason or "",
        )

    def _sign_workflow_signer_notice_values(self):
        """Texts of the closing notices to a signer, in the rendering language."""
        self.ensure_one()
        env = self.env
        request = self.request_id
        company = request.company_id
        kind = env.context.get("sign_workflow_notice") or "cancelled"
        reason = env.context.get("sign_workflow_notice_reason") or ""
        document = request.name or ""
        reference = request.workflow_ref or ""
        args = {"document": document, "reference": reference}
        if kind == "expired":
            subject = env._("Expired request: %(document)s (%(reference)s)", **args)
            paragraphs = [request._sign_workflow_expired_sentence(env, company.name)]
        elif kind == "refused":
            subject = env._(
                "Signature request closed: %(document)s (%(reference)s)", **args
            )
            paragraphs = [
                env._(
                    "The signature request %(reference)s was closed because one of "
                    "the signers refused it.",
                    reference=reference,
                )
            ]
        elif kind == "replaced":
            subject = env._(
                "Your signature is no longer needed: %(document)s (%(reference)s)",
                **args,
            )
            paragraphs = [
                env._(
                    "Your signature is no longer needed on %(document)s "
                    "(%(reference)s). If you think this is a mistake, tell "
                    "%(company_email)s.",
                    company_email=company.email or company.name or "",
                    **args,
                )
            ]
        else:
            subject = env._(
                "Signature request cancelled: %(document)s (%(reference)s)", **args
            )
            paragraphs = [
                env._(
                    "The signature request %(reference)s was cancelled by %(company)s.",
                    reference=reference,
                    company=company.name or "",
                )
            ]
            if reason:
                paragraphs.append(env._("Reason: %(reason)s", reason=reason))
        return {"subject": subject, "paragraphs": paragraphs}

    # What a signer's page receives (R99) ----------------------------------------------
    def get_info(self, access_token=False):
        info = super().get_info(access_token=access_token)
        if not self.request_id.workflow_enabled:
            return info
        items = {}
        for key, item in (self.request_id.signatory_data or {}).items():
            item = dict(item)
            if item.get("role_id") == self.role_id.id and not self.signed_on:
                # Values in the signer's own items were written by others of the
                # same role: the signer fills their own.
                item["value"] = False
            else:
                item.pop("value", None)
                item.pop("default_value", None)
            items[key] = item
        info["items"] = items
        info["partner"] = {
            "id": self.partner_id.id,
            "name": self.partner_id.name,
            "email": mask_email(self.partner_id.email),
        }
        info["workflow"] = True
        return info

    # Write protection (R57) -----------------------------------------------------------
    def _sign_workflow_frozen(self):
        return UserError(
            self.env._("A document already sent to sign cannot be changed.")
        )

    @api.model_create_multi
    def create(self, vals_list):
        if not is_internal(self):
            Request = self.env["sign.oca.request"]
            for vals in vals_list:
                request = Request.browse(vals.get("request_id"))
                if request and request._sign_workflow_sent():
                    raise self._sign_workflow_frozen()
        Request = self.env["sign.oca.request"]
        for vals in vals_list:
            # R14: the step of the signer's role in the request's template.
            request = Request.browse(vals.get("request_id"))
            if "sign_step" not in vals and request.template_id and vals.get("role_id"):
                role = self.env["sign.oca.role"].browse(vals["role_id"])
                vals["sign_step"] = request.template_id._sign_workflow_step_of(role)
        signers = super().create(vals_list)
        for signer, vals in zip(signers, vals_list, strict=True):
            if "otp_channel" not in vals:
                signer._sign_workflow_default_channel()
        return signers

    def _sign_workflow_default_channel(self):
        """R37: no code for the partners of internal users of the company."""
        if self._sign_workflow_is_internal_partner():
            internal(self).write({"otp_channel": "none"})

    def write(self, vals):
        if not is_internal(self) and PROTECTED_SIGNER_FIELDS & set(vals):
            if self.request_id._sign_workflow_sent():
                raise self._sign_workflow_frozen()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sent(self):
        if not is_internal(self) and self.request_id._sign_workflow_sent():
            raise self._sign_workflow_frozen()
