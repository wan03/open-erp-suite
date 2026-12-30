# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

# Context key: the link tracker values (UTM source, mailing) of a variant's
# step mailing, which its emails' links carry in place of the step's (R44).
LINK_TRACKER_VALUES_KEY = "automation_ab_link_tracker_values"


class MailRenderMixin(models.AbstractModel):
    _inherit = "mail.render.mixin"

    @api.model
    def _shorten_links_together(self, htmls, link_tracker_vals, blacklist=None):
        """R44: the links of a variant's emails carry the variant's step
        mailing's UTM values (phase 1 shortens them with the step's)."""
        variant_values = self.env.context.get(LINK_TRACKER_VALUES_KEY)
        if variant_values:
            link_tracker_vals = dict(variant_values)
        return super()._shorten_links_together(
            htmls, link_tracker_vals, blacklist=blacklist
        )
