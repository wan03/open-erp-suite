# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Workflow requests: setup gate, reference, original and fingerprints, write
protection, evidence, retention, cancellation, completion and the source record
(specs/sign_oca_workflow.md sections A, B, G, H, I, J, L and M)."""

import base64
import io
import logging
from datetime import date, datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request as http_request
from odoo.tools import format_date
from odoo.tools.pdf import PdfReader, PdfWriter

from .evidence_format import sha256_hex
from .internal import internal, is_internal

_logger = logging.getLogger(__name__)

BLOCKS_PER_PAGE = 4
SIGNATURE_SIZE = (60 * mm, 20 * mm)
NAME_FIELD_HEIGHT = 7 * mm

CLOSED_STATES = ("2_signed", "3_cancel", "4_refused", "5_expired")
# R57: what nobody may change once a workflow request is sent.
PROTECTED_REQUEST_FIELDS = {
    "data",
    "filename",
    "signatory_data",
    "template_id",
    "record_ref",
    "company_id",
    "original_data",
    "original_filename",
    "original_sha256",
    "current_sha256",
    "final_sha256",
    "workflow_ref",
    "workflow_enabled",
    "signer_ids",
    "verification_code",
    "package_sha256",
    # R27: a sent request's expiry date changes only through the wizard.
    "expiry_date",
}


class SignOcaRequest(models.Model):
    _inherit = "sign.oca.request"

    state = fields.Selection(
        selection_add=[("4_refused", "Refused"), ("5_expired", "Expired")],
        ondelete={
            "4_refused": lambda recs: recs.write({"state": "3_cancel"}),
            "5_expired": lambda recs: recs.write({"state": "3_cancel"}),
        },
    )
    workflow_enabled = fields.Boolean(
        string="Signing workflow",
        readonly=True,
        copy=False,
        help="Set when the request is sent; requests sent before the signing "
        "workflow was installed keep the plain behaviour.",
    )
    workflow_ref = fields.Char(
        string="Reference", readonly=True, copy=False, index=True
    )
    original_data = fields.Binary(
        string="Original document", attachment=True, readonly=True, copy=False
    )
    original_filename = fields.Char(readonly=True, copy=False)
    original_sha256 = fields.Char(
        string="Original SHA-256", readonly=True, copy=False, index=True
    )
    current_sha256 = fields.Char(string="Current SHA-256", readonly=True, copy=False)
    integrity_alert = fields.Boolean(readonly=True, copy=False)
    closed_on = fields.Datetime(readonly=True, copy=False)
    retention_until = fields.Date(string="Keep until", readonly=True, copy=False)
    evidence_event_ids = fields.One2many(
        "sign.oca.evidence.event", "request_id", string="Evidence", readonly=True
    )
    evidence_event_count = fields.Integer(compute="_compute_evidence_event_count")
    cancel_reason = fields.Text(readonly=True, copy=False)
    # Flow (R20, R23, R11)
    expiry_date = fields.Date(string="Deadline", copy=False)
    reminder_interval_days = fields.Integer(string="Remind every (days)")
    reminder_limit = fields.Integer(string="Maximum number of reminders")
    sign_workflow_pending = fields.Char(
        string="Waiting for", compute="_compute_sign_workflow_pending"
    )

    _sign_workflow_reminders_positive = models.Constraint(
        "CHECK(reminder_interval_days >= 0 AND reminder_limit >= 0)",
        "Reminder days and number cannot be negative.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._sign_workflow_flow_defaults(vals)
        return super().create(vals_list)

    def _compute_evidence_event_count(self):
        groups = (
            self.env["sign.oca.evidence.event"]
            .sudo()
            ._read_group(
                [("request_id", "in", self.ids)],
                groupby=["request_id"],
                aggregates=["__count"],
            )
        )
        counts = {request.id: count for request, count in groups}
        for request in self:
            request.evidence_event_count = counts.get(request.id, 0)

    def _compute_display_name(self):
        result = super()._compute_display_name()
        for request in self.filtered("workflow_ref"):
            request.display_name = f"{request.workflow_ref} {request.name}"
        return result

    # Helpers ---------------------------------------------------------------------
    def _sign_workflow_lock(self):
        """R54, R76: serialise signatures and evidence on the request row."""
        if not self.ids:
            return
        self.env.cr.execute(
            "SELECT id FROM sign_oca_request WHERE id IN %s FOR UPDATE",
            [tuple(self.ids)],
        )

    def _sign_workflow_tz(self):
        self.ensure_one()
        return self.company_id._sign_workflow_tz(self.user_id)

    def _sign_workflow_lang(self):
        self.ensure_one()
        return self.company_id._sign_workflow_lang()

    def _sign_workflow_local(self, value):
        """A UTC datetime in the company's time zone (R5), naive."""
        if not value:
            return value
        return (
            pytz.UTC.localize(value)
            .astimezone(self._sign_workflow_tz())
            .replace(tzinfo=None)
        )

    def _sign_workflow_today(self):
        return self._sign_workflow_local(fields.Datetime.now()).date()

    def _sign_workflow_format_date(self, value):
        if not value:
            return ""
        return format_date(self.env, value, lang_code=self.env.lang)

    def _sign_workflow_format_datetime(self, value, with_seconds=False):
        """A UTC datetime shown in the company's time zone (R5)."""
        if not value:
            return ""
        local = self._sign_workflow_local(value)
        pattern = "%H:%M:%S" if with_seconds else "%H:%M"
        return (
            f"{self._sign_workflow_format_date(local.date())} {local.strftime(pattern)}"
        )

    def _sign_workflow_data_raw(self):
        self.ensure_one()
        return base64.b64decode(self.data) if self.data else b""

    def _sign_workflow_data_sha256(self):
        return sha256_hex(self._sign_workflow_data_raw())

    @api.model
    def _sign_workflow_http_meta(self):
        """R78: the client's address and browser, or empty outside HTTP."""
        if not http_request or not getattr(http_request, "httprequest", None):
            return "", ""
        httprequest = http_request.httprequest
        route = httprequest.access_route
        address = route[-1] if route else httprequest.remote_addr or ""
        return address or "", httprequest.headers.get("User-Agent", "") or ""

    def _sign_workflow_actor(self, actor=None):
        if actor:
            return actor
        user = self.env.user
        if user._is_public() or user._is_superuser():
            return "system"
        return f"user:{user.name}"

    def _sign_workflow_event(
        self, event_type, signer=None, data=None, actor=None, doc_sha256=None
    ):
        """Append an evidence event (R73), only on sent workflow requests."""
        self.ensure_one()
        if not self.workflow_enabled or not self.workflow_ref:
            return self.env["sign.oca.evidence.event"]
        ip, user_agent = self._sign_workflow_http_meta()
        return self.env["sign.oca.evidence.event"]._sign_workflow_append(
            self,
            event_type,
            signer=signer,
            data=data,
            actor=self._sign_workflow_actor(actor),
            ip=ip,
            user_agent=user_agent,
            doc_sha256=doc_sha256 or self.current_sha256,
        )

    def _sign_workflow_note(self, body):
        """R12: a short internal note in Spanish, no e-mail to followers."""
        self.ensure_one()
        self.sudo().message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _sign_workflow_activity(self, summary, note=None, user=None):
        self.ensure_one()
        user = user or self.user_id
        if not user or not user.active:
            return False
        return self.sudo().activity_schedule(
            "mail.mail_activity_data_todo",
            summary=summary,
            note=note,
            user_id=user.id,
        )

    def _sign_workflow_es(self):
        """The records in the signers' language (R146)."""
        self.ensure_one()
        return self.with_context(lang=self._sign_workflow_lang())

    def _sign_workflow_retention_sentence(self):
        """R32 {conservacion}: the retention sentence of L4."""
        years = self.company_id._sign_workflow_retention_years()
        return self.env._(
            "for at least %(years)s years from when the request is completed or closed",
            years=years,
        )

    def _sign_workflow_technical_data_sentence(self):
        """R32 {datos_tecnicos}, R109: the data sentence of L2."""
        if self.company_id.sign_workflow_technical_data == "ip_browser_location":
            return self.env._(
                "the IP address and the browser you act from and, if you allow it "
                "in your browser, your approximate location"
            )
        return self.env._("the IP address and the browser you act from")

    def _sign_workflow_signers(self):
        """Active signers (R66): those not replaced."""
        return self.signer_ids.filtered(lambda s: s.workflow_state != "replaced")

    def _sign_workflow_check_manage(self):
        """R143: the responsible, or a user of «All Documents»."""
        user = self.env.user
        if self.env.su or user.has_group("sign_oca.sign_oca_group_manager"):
            return True
        for request in self:
            if request.user_id != user:
                raise AccessError(
                    self.env._(
                        "Only the responsible of %(name)s or a sign manager can do "
                        "this.",
                        name=request.display_name,
                    )
                )
        return True

    def _sign_workflow_close(self):
        """R113: closing date and retention, fixed when the request closes."""
        now = fields.Datetime.now()
        for request in self:
            years = request.company_id._sign_workflow_retention_years()
            closed = request._sign_workflow_local(now).date()
            internal(request).write(
                {
                    "closed_on": now,
                    "retention_until": closed + relativedelta(years=years),
                }
            )

    # Sending ---------------------------------------------------------------------
    def _sign_workflow_send_checks(self):
        """R3, R50, R108, R112: why the request cannot be sent, as UserError."""
        self.ensure_one()
        company = self.company_id
        env = self.env
        if not company._sign_workflow_legal_ready():
            raise UserError(
                env._(
                    "Before sending documents to sign, a sign administrator must "
                    "choose the legal settings in Settings > Electronic signature."
                )
            )
        if not env["sign.oca.consent.text"]._sign_workflow_active_for(company):
            raise UserError(
                env._(
                    "Activate a consent text in Spanish before sending documents to "
                    "sign."
                )
            )
        signers = self._sign_workflow_signers()
        if not signers:
            raise UserError(env._("Add at least one signer."))
        for signer in signers:
            if not signer.partner_id.email:
                raise UserError(
                    env._(
                        "The signer %(name)s has no e-mail address.",
                        name=signer.partner_id.name,
                    )
                )
        seen = set()
        for signer in signers:
            key = (signer.partner_id.id, signer.role_id.id)
            if key in seen:
                raise UserError(
                    env._(
                        "%(name)s appears twice with the same role.",
                        name=signer.partner_id.name,
                    )
                )
            seen.add(key)
        if self.record_ref and self.record_ref._name == "account.move":
            raise UserError(
                env._(
                    "Electronic fiscal documents are signed with the company's "
                    "digital certificate, not with this process."
                )
            )
        if company.sign_workflow_agreement_basis == "prior_agreement":
            for signer in signers:
                if signer._sign_workflow_is_internal_partner():
                    continue
                commercial = signer.partner_id.commercial_partner_id
                if not commercial.sudo().sign_agreement_ids:
                    raise UserError(
                        env._(
                            "%(name)s has no recorded prior agreement to sign "
                            "electronically.",
                            name=commercial.name,
                        )
                    )
        for signer in signers:
            reason = signer._sign_workflow_channel_unavailable()
            if reason:
                raise UserError(
                    env._(
                        "The code cannot be sent to %(name)s by %(channel)s: "
                        "%(reason)s.",
                        name=signer.partner_id.name,
                        channel=signer._sign_workflow_channel_label(),
                        reason=reason,
                    )
                )
        return True

    def action_send(self, sign_now=False, message=""):
        """R1, R15: a workflow request keeps sign_oca's effects of sending (log,
        state, tokens) and invites only the signers of the open step."""
        self.ensure_one()
        if self.state != "1_draft":
            return super().action_send(sign_now=sign_now, message=message)
        self._sign_workflow_send_checks()
        if self.expiry_date and self.expiry_date < self._sign_workflow_today():
            # R20
            raise UserError(self.env._("The deadline has already passed."))
        self._sign_workflow_before_send()
        raw = self._sign_workflow_data_raw()
        digest = sha256_hex(raw)
        today = self._sign_workflow_today()
        reference = self._sign_workflow_next_reference(today)
        values = {
            "workflow_enabled": True,
            "workflow_ref": reference,
            "original_data": self.data,
            "original_filename": self.filename or f"{reference}.pdf",
            "original_sha256": digest,
            "current_sha256": digest,
        }
        if self.company_id.sign_workflow_technical_data != "ip_browser_location":
            values["ask_location"] = False
        internal(self).write(values)
        # sign_oca's effects of sending (F1), without its e-mail to every signer.
        self._set_action_log("validate")
        internal(self).write({"state": "0_sent"})
        for number, signer in enumerate(self.signer_ids.sorted("id"), 1):
            signer._portal_ensure_token()
            internal(signer).write({"workflow_key": f"S{number}"})
        self._sign_workflow_event(
            "sent",
            data={
                "signers": len(self.signer_ids),
                "original_filename": values["original_filename"],
            },
        )
        self._sign_workflow_note(
            self._sign_workflow_es().env._("Sent to sign as %(ref)s.", ref=reference)
        )
        self._sign_workflow_start(sign_now=sign_now, message=message)
        return True

    def _sign_workflow_before_send(self):
        """Hook run after the checks and before anything is written."""
        return True

    def _sign_workflow_start(self, sign_now=False, message=""):
        """Invite the open step (R15); the others wait."""
        self._sign_workflow_open_next_step(sign_now=sign_now, message=message)

    def _sign_workflow_open_next_step(self, sign_now=False, message=""):
        """R15, R18: invite the signers of the lowest step that has someone who has
        not signed; signers of later steps wait."""
        self.ensure_one()
        pending = self._sign_workflow_signers().filtered(
            lambda s: s.workflow_state not in ("signed", "refused")
        )
        if not pending:
            return self.env["sign.oca.request.signer"]
        open_step = min(pending.mapped(lambda s: s._sign_workflow_step()))
        to_invite = self.env["sign.oca.request.signer"]
        for signer in pending:
            if signer._sign_workflow_step() == open_step:
                if signer.workflow_state != "invited":
                    to_invite |= signer
            elif signer.workflow_state != "waiting":
                internal(signer).write({"workflow_state": "waiting"})
        for signer in to_invite:
            signer._sign_workflow_invite(sign_now=sign_now, message=message)
        return to_invite

    @api.model
    def _sign_workflow_next_reference(self, day):
        """R8: FIRMA-<year>-<5 digits>, one sequence per company."""
        company = self.company_id or self.env.company
        Sequence = self.env["ir.sequence"].sudo()
        code = "sign.oca.workflow.request"
        sequence = Sequence.search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if not sequence:
            sequence = Sequence.create(
                {
                    "name": f"Firma electrónica {company.name}",
                    "code": code,
                    "prefix": "FIRMA-%(range_year)s-",
                    "padding": 5,
                    "company_id": company.id,
                    "use_date_range": True,
                    "implementation": "no_gap",
                }
            )
        return sequence.with_company(company).next_by_id(sequence_date=day)

    # Write protection (R57) and deletion (R114) -------------------------------------
    def _sign_workflow_sent(self):
        return self.filtered(lambda r: r.workflow_enabled and r.state != "1_draft")

    def write(self, vals):
        if not is_internal(self) and PROTECTED_REQUEST_FIELDS & set(vals):
            if self._sign_workflow_sent():
                raise UserError(
                    self.env._("A document already sent to sign cannot be changed.")
                )
        if (
            not is_internal(self)
            and vals.get("state")
            and self.filtered(lambda r: r.workflow_enabled and r.state in CLOSED_STATES)
        ):
            # R7: a closed request never changes state again.
            raise UserError(self.env._("A closed request cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_kept(self):
        """R114: sent requests are kept while open and until their retention date."""
        today = fields.Date.context_today(self)
        for request in self._sign_workflow_sent():
            if request.state not in CLOSED_STATES or not request.retention_until:
                raise UserError(
                    self.env._(
                        "This request is open and must be kept; cancel it first."
                    )
                )
            if request.retention_until >= today:
                raise UserError(
                    self.env._(
                        "This request must be kept until %(date)s.",
                        date=request._sign_workflow_format_date(
                            request.retention_until
                        ),
                    )
                )
            if not self.env.su and not self.env.user.has_group(
                "sign_oca.sign_oca_group_admin"
            ):
                raise AccessError(
                    self.env._(
                        "Only a sign administrator can delete a request after its "
                        "retention period."
                    )
                )

    # sign_oca overrides ------------------------------------------------------------
    def _check_signed(self):
        """R66: a workflow request is complete when every active signer signed."""
        self.ensure_one()
        if not self.workflow_enabled:
            return super()._check_signed()
        if self.state != "0_sent":
            return
        if all(self._sign_workflow_signers().mapped("signed_on")):
            internal(self).write({"state": "2_signed"})

    def action_send_signed_request(self):
        """R91: sign_oca's copy e-mail is replaced for workflow requests."""
        others = self - self.filtered("workflow_enabled")
        if not others:
            return None
        return super(SignOcaRequest, others).action_send_signed_request()

    # Evidence check (R77) -------------------------------------------------------------
    def _sign_workflow_check_chain(self):
        self.ensure_one()
        ok, number, last = self.env["sign.oca.evidence.event"]._sign_workflow_check(
            self
        )
        if ok:
            return self.env._(
                "Complete record: %(n)s events, last hash %(hash)s.",
                n=number,
                hash=last,
            )
        return self.env._("The record does not match from event %(n)s on.", n=number)

    def action_sign_workflow_check_evidence(self):
        self.ensure_one()
        message = self._sign_workflow_check_chain()
        ok = self.env["sign.oca.evidence.event"]._sign_workflow_check(self)[0]
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Evidence check"),
                "message": message,
                "type": "success" if ok else "danger",
                "sticky": not ok,
            },
        }

    def action_sign_workflow_events(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Evidence"),
            "res_model": "sign.oca.evidence.event",
            "view_mode": "list,form",
            "domain": [("request_id", "=", self.id)],
            "context": {"create": False},
        }

    # Expiry (R21) ---------------------------------------------------------------------
    def _sign_workflow_deadline(self):
        """R21: the UTC instant after which the request is expired, or None."""
        self.ensure_one()
        expiry = getattr(self, "expiry_date", False)
        if not expiry:
            return None
        local_end = datetime.combine(expiry + timedelta(days=1), time.min)
        tz = self._sign_workflow_tz()
        return tz.localize(local_end).astimezone(pytz.UTC).replace(tzinfo=None)

    def _sign_workflow_is_past_expiry(self):
        deadline = self._sign_workflow_deadline()
        return bool(deadline and fields.Datetime.now() >= deadline)

    def _sign_workflow_can_act(self):
        """R7, R21: a signer can act only on a sent request before its deadline."""
        self.ensure_one()
        return self.state == "0_sent" and not self._sign_workflow_is_past_expiry()

    @api.model
    def _sign_workflow_date(self, value):
        return value if isinstance(value, date) else fields.Date.to_date(value)

    # Flow: expiry, reminders and the hourly job (R20-R27) --------------------------
    @api.model
    def _sign_workflow_flow_defaults(self, vals):
        """R20, R23: expiry and reminders from the template, else the company."""
        template = self.env["sign.oca.template"].browse(vals.get("template_id"))
        company = (
            self.env["res.company"].browse(vals.get("company_id")) or self.env.company
        )
        if template:
            days = template.validity_days
            interval = template.reminder_interval_days
            limit = template.reminder_limit
        else:
            days = company.sign_workflow_validity_days
            interval = company.sign_workflow_reminder_interval
            limit = company.sign_workflow_reminder_limit
        if "expiry_date" not in vals:
            today = company._sign_workflow_today()
            vals["expiry_date"] = today + timedelta(days=days) if days > 0 else False
        vals.setdefault("reminder_interval_days", interval)
        vals.setdefault("reminder_limit", limit)
        return vals

    @api.depends("signer_ids.workflow_state", "signer_ids.partner_id")
    def _compute_sign_workflow_pending(self):
        """R11: who the request is waiting for now."""
        for request in self:
            invited = request.signer_ids.filtered(
                lambda s: s.workflow_state == "invited" and not s.signed_on
            )
            request.sign_workflow_pending = ", ".join(invited.partner_id.mapped("name"))

    def _sign_workflow_change_expiry(self, new_date, reason):
        """R27: a later expiry date, or none, with a reason; never on an expired
        request."""
        self.ensure_one()
        self._sign_workflow_check_manage()
        new_date = self._sign_workflow_date(new_date) if new_date else False
        if self.state == "5_expired" or (
            self.state == "0_sent" and self._sign_workflow_is_past_expiry()
        ):
            raise UserError(
                self.env._("An expired request cannot be reopened. Create a new one.")
            )
        if not self.workflow_enabled or self.state != "0_sent":
            raise UserError(
                self.env._("Only the expiry date of a sent request can be changed.")
            )
        reason = (reason or "").strip()
        if not reason:
            raise UserError(self.env._("Enter the reason for the change."))
        old_date = self.expiry_date
        if new_date and (
            (old_date and new_date <= old_date)
            or new_date < self._sign_workflow_today()
        ):
            raise UserError(
                self.env._("The new expiry date must be later than the current one.")
            )
        self._sign_workflow_lock()
        internal(self).write({"expiry_date": new_date})
        self._sign_workflow_event(
            "expiry_changed",
            data={
                "old": str(old_date) if old_date else "",
                "new": str(new_date) if new_date else "",
                "reason": reason,
            },
        )
        env = self._sign_workflow_es().env
        self._sign_workflow_note(
            env._(
                "Expiry date changed from %(old)s to %(new)s: %(reason)s",
                old=self._sign_workflow_format_date(old_date) if old_date else "-",
                new=self._sign_workflow_format_date(new_date) if new_date else "-",
                reason=reason,
            )
        )
        return True

    def action_sign_workflow_change_expiry(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Change the expiry date"),
            "res_model": "sign.oca.workflow.expiry",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_request_id": self.id,
                "default_expiry_date": self.expiry_date,
            },
        }

    def action_sign_workflow_cancel(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Cancel the request"),
            "res_model": "sign.oca.workflow.cancel",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id},
        }

    @api.model
    def _cron_sign_workflow(self):
        """R22, R24, R95: «Firma: vencimientos y recordatorios», every hour."""
        due = self.search(
            [
                ("workflow_enabled", "=", True),
                ("state", "=", "0_sent"),
                ("expiry_date", "!=", False),
            ]
        ).filtered(lambda r: r._sign_workflow_is_past_expiry())
        for request in due:
            request._sign_workflow_expire()
        self.env["sign.oca.request.signer"]._sign_workflow_send_reminders()
        self.env["sign.oca.workflow.throttle"]._cleanup()
        self._sign_workflow_cron_hook()
        return True

    @api.model
    def _sign_workflow_cron_hook(self):
        """R46: codes past their expiry; spent codes older than 30 days."""
        self.env["sign.oca.otp"]._sign_workflow_cron()
        return True

    def _sign_workflow_expire(self):
        """R22: the request expired without completing."""
        self.ensure_one()
        self._sign_workflow_lock()
        self.invalidate_recordset(["state"])
        if self.state != "0_sent":
            return False
        internal(self).write({"state": "5_expired"})
        self._sign_workflow_event(
            "expired", data={"expiry_date": str(self.expiry_date)}
        )
        self._sign_workflow_close()
        env = self._sign_workflow_es().env
        date_text = self._sign_workflow_format_date(self.expiry_date)
        self._sign_workflow_note(
            env._("Expired on %(date)s without being completed.", date=date_text)
        )
        self._sign_workflow_notify_responsible("expired")
        for signer in self._sign_workflow_signers().filtered(
            lambda s: s.workflow_state == "invited" and not s.signed_on
        ):
            signer._sign_workflow_send_notice("expired")
        self._sign_workflow_activity(env._("Expired signature request"))
        return True

    # Notices (R22, R61, R69) ----------------------------------------------------------
    def _sign_workflow_notify_responsible(self, kind, **values):
        """E-mail the responsible about the request (R22 expiry, R61 refusal)."""
        self.ensure_one()
        if not self.user_id.email:
            return self.env["mail.mail"]
        template = self.env.ref(
            "sign_oca_workflow.mail_template_responsible_notice"
        ).sudo()
        mail_id = template.with_context(
            sign_workflow_notice=kind, sign_workflow_notice_values=values
        ).send_mail(
            self.id,
            email_values={"model": False, "res_id": False, "recipient_ids": []},
        )
        return self.env["mail.mail"].sudo().browse(mail_id)

    def _sign_workflow_notice_values(self):
        """Texts of the notice e-mails to the responsible (R22, R61), in the
        rendering language."""
        self.ensure_one()
        env = self.env
        kind = env.context.get("sign_workflow_notice") or "expired"
        extra = env.context.get("sign_workflow_notice_values") or {}
        document = self.name or ""
        reference = self.workflow_ref or ""
        company = self.company_id.name or ""
        if kind == "refused":
            return {
                "subject": env._(
                    "Signature refused: %(document)s (%(reference)s)",
                    document=document,
                    reference=reference,
                ),
                "paragraphs": [
                    env._(
                        "%(name)s refused to sign «%(document)s» (%(reference)s). "
                        "The request is closed.",
                        name=extra.get("name") or "",
                        document=document,
                        reference=reference,
                    ),
                    env._("Reason: %(reason)s", reason=extra.get("reason") or ""),
                ],
            }
        return {
            "subject": env._(
                "Expired request: %(document)s (%(reference)s)",
                document=document,
                reference=reference,
            ),
            "paragraphs": [
                self._sign_workflow_expired_sentence(env, company),
            ],
        }

    def _sign_workflow_expired_sentence(self, env, company):
        date_text = (
            self._sign_workflow_format_date(self.expiry_date)
            if self.expiry_date
            else ""
        )
        return env._(
            "The request expired on %(date)s without being completed. It can no "
            "longer be signed. If the signature is still needed, %(company)s will "
            "send you a new request.",
            date=date_text,
            company=company,
        )

    def _sign_workflow_cancel_notices(self, reason, include_reason):
        """R69: who was invited or signed learns of the cancellation."""
        for signer in self._sign_workflow_signers().filtered(
            lambda s: s.workflow_state in ("invited", "signed")
        ):
            signer._sign_workflow_send_notice(
                "cancelled", reason=reason if include_reason else ""
            )
        return True

    # Integrity (R56) ------------------------------------------------------------------
    def _sign_workflow_integrity_failure(self, found):
        self.ensure_one()
        expected = self.current_sha256
        self._sign_workflow_event(
            "integrity_failure",
            data={"expected_sha256": expected, "found_sha256": found},
        )
        internal(self).write({"integrity_alert": True})
        env = self._sign_workflow_es().env
        self._sign_workflow_activity(
            env._("Document changed outside the signing process"),
            note=env._(
                "The PDF of %(ref)s no longer matches its last fingerprint. Cancel "
                "the request and send a new one.",
                ref=self.workflow_ref,
            ),
        )

    # Steps ----------------------------------------------------------------------------
    def _sign_workflow_step_count(self):
        self.ensure_one()
        steps = {s._sign_workflow_step() for s in self._sign_workflow_signers()}
        return len(steps) or 1

    # Cancellation (R68-R70) -----------------------------------------------------------
    def cancel(self, reason=None, include_reason=False):
        """R70: the single entry point; a workflow request needs a reason."""
        workflow = self.filtered("workflow_enabled")
        for request in workflow:
            if request.state not in ("1_draft", "0_sent"):
                raise UserError(self.env._("A closed request cannot be cancelled."))
            if not (reason or "").strip():
                raise UserError(self.env._("Enter the reason for the cancellation."))
        result = None
        if self - workflow:
            result = super(SignOcaRequest, self - workflow).cancel()
        for request in workflow:
            if not is_internal(request):
                request._sign_workflow_check_manage()
            reason = reason.strip()
            internal(request).write({"state": "3_cancel", "cancel_reason": reason})
            request._set_action_log("cancel")
            request._sign_workflow_event(
                "cancelled",
                data={
                    "reason": reason,
                    "user": request.env.user.name,
                    "include_reason": bool(include_reason),
                },
            )
            request._sign_workflow_close()
            request._sign_workflow_note(
                request._sign_workflow_es().env._(
                    "Cancelled: %(reason)s", reason=reason
                )
            )
            request._sign_workflow_cancel_notices(reason, include_reason)
        return result

    # Completion (R85, R121) -----------------------------------------------------------
    def _sign_workflow_complete(self):
        """R85: everything that happens when the last active signer signs."""
        self.ensure_one()
        self._sign_workflow_finalize()
        self._sign_workflow_close()
        self._sign_workflow_note(
            self._sign_workflow_es().env._(
                "Completed: every signer signed (%(ref)s).", ref=self.workflow_ref
            )
        )
        self._sign_workflow_run_source_hook()

    def _sign_workflow_finalize(self):
        """R86-R92: hook for the final document, evidence and certificate."""
        self._sign_workflow_event(
            "completed",
            data={"signers": len(self._sign_workflow_signers())},
        )

    def _sign_workflow_run_source_hook(self):
        """R121: tell the source record; a failure does not undo the completion."""
        record = self.record_ref
        if not record or not hasattr(record, "_sign_workflow_on_completed"):
            return
        data = {"model": record._name}
        try:
            with self.env.cr.savepoint():
                result = record._sign_workflow_on_completed(self)
            data.update(result or {})
        except Exception as error:  # noqa: BLE001 - R121: any failure is recorded
            _logger.info("Source hook of %s failed: %s", self.workflow_ref, error)
            data["error"] = str(error)[:1000]
            document = self.name
            self._sign_workflow_activity(
                self._sign_workflow_es().env._(
                    "Could not update %(document)s after signing", document=document
                ),
                note=str(error)[:1000],
            )
        self._sign_workflow_event("source_updated", data=data)

    # Source records (R115-R119) -------------------------------------------------------
    @api.model
    def _sign_workflow_requests_of(self, records, states=None):
        refs = [f"{record._name},{record.id}" for record in records]
        domain = [("record_ref", "in", refs), ("workflow_enabled", "=", True)]
        if states:
            domain.append(("state", "in", list(states)))
        return self.sudo().search(domain)

    @api.model
    def _sign_workflow_source_changed(self, records):
        """R119: a watched field of the source changed: cancel its sent requests
        and tell the user who made the change."""
        requests = self._sign_workflow_requests_of(records, states=["0_sent"])
        for request in requests:
            # The reason is kept and sent to the signers: in their language (R146).
            reason = request._sign_workflow_es().env._(
                "The source document changed after it was sent to sign."
            )
            internal(request).cancel(reason=reason, include_reason=True)
            message = self.env._(
                "The signature request %(ref)s was cancelled because the document "
                "changed.",
                ref=request.workflow_ref,
            )
            self.env.user._bus_send(
                "simple_notification",
                {"type": "warning", "message": message, "sticky": True},
            )
        return requests

    @api.model
    def _sign_workflow_signature_pages(
        self, base_pdf, lines, document_name, reference, date_text
    ):
        """R117: the record's PDF followed by «Página de firmas» pages.

        `lines` are dicts with role, partner and step. Returns the PDF bytes and the
        sign_oca items (signatory_data) of the blocks.
        """
        reader = PdfReader(io.BytesIO(base_pdf))
        last_box = reader.pages[-1].mediaBox
        width, height = float(last_box.getWidth()), float(last_box.getHeight())
        ordered = sorted(enumerate(lines), key=lambda pair: (pair[1]["step"], pair[0]))
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=(width, height), invariant=1)
        margin = 20 * mm
        header = 30 * mm
        block_height = (height - 2 * margin - header) / BLOCKS_PER_PAGE
        signature_field = self.env.ref("sign_oca.sign_field_signature")
        name_field = self.env.ref("sign_oca.sign_field_name")
        heading = self.env._("Signature page of %(document)s", document=document_name)
        subheading = self.env._(
            "Reference: %(reference)s · Date: %(date)s",
            reference=reference or "",
            date=date_text or "",
        )
        name_label = self.env._("Name and position")
        base_pages = len(reader.pages)
        items = {}
        number = 0
        for index, (_position, line) in enumerate(ordered):
            slot = index % BLOCKS_PER_PAGE
            if slot == 0:
                if index:
                    pdf.showPage()
                pdf.setFont("Helvetica-Bold", 14)
                pdf.drawString(margin, height - margin - 6 * mm, heading)
                pdf.setFont("Helvetica", 10)
                pdf.drawString(margin, height - margin - 13 * mm, subheading)
            page = base_pages + index // BLOCKS_PER_PAGE + 1
            top = height - margin - header - slot * block_height
            pdf.setFont("Helvetica-Bold", 11)
            pdf.drawString(margin, top - 5 * mm, line["role"].name or "")
            pdf.setFont("Helvetica", 10)
            pdf.drawString(margin, top - 10 * mm, line["partner"].name or "")
            sig_top = top - 13 * mm
            sig_w, sig_h = SIGNATURE_SIZE
            pdf.setStrokeColor(HexColor("#999999"))
            pdf.line(margin, sig_top - sig_h, margin + sig_w, sig_top - sig_h)
            name_top = sig_top - sig_h - 3 * mm
            pdf.setFont("Helvetica", 8)
            pdf.drawString(margin, name_top - NAME_FIELD_HEIGHT - 3 * mm, name_label)
            for field, box, required, label in (
                (signature_field, (sig_top, sig_w, sig_h), True, signature_field.name),
                (name_field, (name_top, sig_w, NAME_FIELD_HEIGHT), False, name_label),
            ):
                number += 1
                box_top, box_w, box_h = box
                items[str(number)] = {
                    "id": number,
                    "field_id": field.id,
                    "field_type": field.field_type,
                    "name": label,
                    "role_id": line["role"].id,
                    "page": page,
                    "position_x": margin / width * 100,
                    "position_y": (height - box_top) / height * 100,
                    "width": box_w / width * 100,
                    "height": box_h / height * 100,
                    "required": required,
                    "value": False,
                    "default_value": field.default_value or False,
                    "placeholder": label,
                    "tabindex": number,
                }
        pdf.showPage()
        pdf.save()
        writer = PdfWriter()
        for page in reader.pages:
            writer.addPage(page)
        for page in PdfReader(io.BytesIO(buffer.getvalue())).pages:
            writer.addPage(page)
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue(), items
