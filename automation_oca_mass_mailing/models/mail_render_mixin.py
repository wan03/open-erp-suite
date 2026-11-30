# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from .mail_mail import SHORTEN_SKIP_KEY


class MailRenderMixin(models.AbstractModel):
    _inherit = "mail.render.mixin"

    @api.model
    def _shorten_links(self, html, link_tracker_vals, blacklist=None, base_url=None):
        """Leave the local links named in the context alone (R44).

        automation_oca shortens every link of an automation email when it is
        sent, with no skip list, which would turn Community's unsubscribe
        placeholder into a tracked short link."""
        skip = self.env.context.get(SHORTEN_SKIP_KEY)
        if skip:
            blacklist = list(blacklist or []) + [
                item for item in skip if item not in (blacklist or [])
            ]
        return super()._shorten_links(
            html, link_tracker_vals, blacklist=blacklist, base_url=base_url
        )
