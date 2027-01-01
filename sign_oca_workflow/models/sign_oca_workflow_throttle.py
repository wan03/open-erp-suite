# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import api, fields, models

from .evidence_format import sha256_hex

LIMITS = {
    # R95: 20 failed token checks in 10 minutes block signer routes for 10 minutes.
    "token": (20, timedelta(minutes=10)),
    # R83: 10 lookups per minute on the check page.
    "check": (10, timedelta(minutes=1)),
}


class SignOcaWorkflowThrottle(models.Model):
    """Failed token checks and check-page lookups per address (R83, R95).

    Only a digest of the address is kept, and only for 24 hours.
    """

    _name = "sign.oca.workflow.throttle"
    _description = "Signing workflow rate limit"
    _log_access = False

    kind = fields.Selection([("token", "Token"), ("check", "Check")], required=True)
    ip_digest = fields.Char(required=True, index=True)
    at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)

    @api.model
    def _digest(self, address):
        return sha256_hex((address or "").encode())

    @api.model
    def _is_blocked(self, kind, address):
        limit, window = LIMITS[kind]
        since = fields.Datetime.now() - window
        count = self.sudo().search_count(
            [
                ("kind", "=", kind),
                ("ip_digest", "=", self._digest(address)),
                ("at", ">", since),
            ]
        )
        return count >= limit

    @api.model
    def _hit(self, kind, address):
        return self.sudo().create({"kind": kind, "ip_digest": self._digest(address)})

    @api.model
    def _cleanup(self):
        """R95: addresses are kept for 24 hours only."""
        limit = fields.Datetime.now() - timedelta(hours=24)
        self.sudo().search([("at", "<", limit)]).unlink()
