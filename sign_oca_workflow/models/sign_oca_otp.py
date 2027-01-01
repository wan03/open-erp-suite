# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""One-time signing codes (specs/sign_oca_workflow.md section F).

The code itself is never stored: only an HMAC of it, keyed with the database
secret, in a field that no group can read through the ORM (R39, R48).
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models

CODE_LIFETIME = timedelta(minutes=10)
KEEP_SPENT_CODES = timedelta(days=30)
OTP_STATES = [
    ("active", "Active"),
    ("used", "Used"),
    ("superseded", "Replaced by a newer code"),
    ("expired", "Expired code"),
    ("locked", "Locked after wrong entries"),
    ("failed", "Not delivered"),
]


class SignWorkflowDeliveryError(Exception):
    """R49: raised by a channel's delivery method; `reason` never holds the code."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class SignOcaOtp(models.Model):
    _name = "sign.oca.otp"
    _description = "One-time signing code"
    _order = "created_on, id"

    signer_id = fields.Many2one(
        "sign.oca.request.signer",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    request_id = fields.Many2one(
        related="signer_id.request_id", store=True, index=True, readonly=True
    )
    company_id = fields.Many2one(
        related="signer_id.request_id.company_id", store=True, readonly=True
    )
    channel = fields.Selection(
        selection="_sign_workflow_channels", required=True, readonly=True
    )
    destination_masked = fields.Char(string="Sent to", readonly=True)
    code_hmac = fields.Char(
        string="Code digest",
        readonly=True,
        copy=False,
        groups="sign_oca_workflow.group_sign_workflow_nobody",
    )
    created_on = fields.Datetime(
        required=True, readonly=True, default=fields.Datetime.now
    )
    expires_on = fields.Datetime(required=True, readonly=True)
    failed_attempts = fields.Integer(readonly=True)
    state = fields.Selection(
        OTP_STATES, required=True, default="active", readonly=True, index=True
    )
    delivery_status = fields.Selection(
        [
            ("pending", "Not handed over yet"),
            ("sent", "Handed to the channel"),
            ("delivered", "Delivered"),
            ("read", "Read"),
            ("failed", "Delivery failed"),
        ],
        default="pending",
        readonly=True,
    )
    provider_message_id = fields.Char(string="Message id", readonly=True)
    failure_reason = fields.Char(readonly=True)

    @api.model
    def _sign_workflow_channels(self):
        return self.env["sign.oca.request.signer"]._sign_workflow_channels()

    # The code ------------------------------------------------------------------------
    @api.model
    def _sign_workflow_new_code(self):
        """R41: six decimal digits from the system's secure generator."""
        return f"{secrets.randbelow(1_000_000):06d}"

    def _sign_workflow_hmac(self, code):
        """R39: hex HMAC-SHA256 of "<id>:<code>" keyed with the database secret."""
        self.ensure_one()
        secret = self.env["ir.config_parameter"].sudo().get_param("database.secret")
        message = f"{self.id}:{code}".encode()
        return hmac.new((secret or "").encode(), message, hashlib.sha256).hexdigest()

    def _sign_workflow_matches(self, code):
        """R43: constant-time comparison with the stored digest."""
        self.ensure_one()
        stored = self.sudo().code_hmac or ""
        return hmac.compare_digest(stored, self._sign_workflow_hmac(code or ""))

    def _sign_workflow_is_valid(self, now=None):
        self.ensure_one()
        now = now or fields.Datetime.now()
        return self.state == "active" and self.expires_on >= now

    # Delivery (R40, R49) -------------------------------------------------------------
    def _sign_workflow_deliver(self, code):
        self.ensure_one()
        method = getattr(self, f"_sign_workflow_deliver_{self.channel}", None)
        if method is None:
            raise SignWorkflowDeliveryError(
                self.env._(
                    "The channel %(channel)s is not installed.", channel=self.channel
                )
            )
        return method(code)

    def _sign_workflow_deliver_email(self, code):
        """R40: an e-mail to the signer only, sent at once and deleted once sent;
        a failed one is deleted too, so that the code is never kept."""
        self.ensure_one()
        signer = self.signer_id
        request = signer.request_id
        company = request.company_id
        env = signer._sign_workflow_texts()
        lines = [
            env._("Your verification code is: %(code)s", code=code),
            env._("It expires in 10 minutes."),
            env._(
                "If you did not ask for this code, do not share it with anyone and "
                "tell %(email)s.",
                email=company.email or company.name,
            ),
        ]
        body = Markup("").join(Markup("<p>%s</p>") % escape(line) for line in lines)
        mail = (
            self.env["mail.mail"]
            .sudo()
            .create(
                {
                    "subject": env._(
                        "Your code to sign %(document)s", document=request.name
                    ),
                    "body_html": body,
                    "email_from": company.email_formatted or company.email,
                    "email_to": signer._sign_workflow_destination_email(),
                    "auto_delete": True,
                    "is_notification": False,
                }
            )
        )
        mail.send(raise_exception=False)
        if not mail.exists():
            return True
        # Whatever happened, the e-mail holding the code is not kept.
        state, reason = mail.state, mail.failure_reason
        mail.unlink()
        if state == "sent":
            return True
        if state == "outgoing" and self.env["ir.mail_server"]._disable_send():
            # Sending is switched off (tests): the e-mail was handed over.
            return True
        raise SignWorkflowDeliveryError(
            reason or self.env._("The mail server did not send the e-mail.")
        )

    # Hourly job (R46) ----------------------------------------------------------------
    @api.model
    def _sign_workflow_cron(self):
        now = fields.Datetime.now()
        Otp = self.sudo()
        Otp.search([("state", "=", "active"), ("expires_on", "<", now)]).write(
            {"state": "expired"}
        )
        Otp.search(
            [("state", "!=", "active"), ("created_on", "<", now - KEEP_SPENT_CODES)]
        ).unlink()
