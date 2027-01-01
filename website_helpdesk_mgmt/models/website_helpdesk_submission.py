# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

from odoo import api, fields, models


class WebsiteHelpdeskSubmission(models.Model):
    """One ticket sent from the public form. It keeps a keyed hash of the
    visitor's address, never the address itself, and lives one day."""

    _name = "website.helpdesk.submission"
    _description = "Ticket sent from the website form"
    _log_access = False

    visitor_key = fields.Char(required=True, index=True, readonly=True)
    submitted_at = fields.Datetime(
        required=True, index=True, readonly=True, default=fields.Datetime.now
    )

    @api.autovacuum
    def _gc_old_submissions(self):
        self.sudo().search(
            [("submitted_at", "<", fields.Datetime.now() - timedelta(days=1))]
        ).unlink()
