# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models

from .website import RETURN_FEES, RETURN_POLICIES

RETURN_FIELDS = {
    "website_seo_return_policy": "seo_return_policy",
    "website_seo_return_days": "seo_return_days",
    "website_seo_return_fees": "seo_return_fees",
}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    website_seo_business_type = fields.Selection(
        related="website_id.seo_business_type", readonly=False
    )
    website_seo_price_range = fields.Char(
        related="website_id.seo_price_range", readonly=False
    )
    # The return fields are checked together (R40), so they are written to the
    # website in one go by set_values() rather than one by one as related fields.
    website_seo_return_policy = fields.Selection(
        RETURN_POLICIES,
        string="Returns",
        compute="_compute_website_seo_returns",
        store=True,
        readonly=False,
    )
    website_seo_return_days = fields.Integer(
        string="Return window (days)",
        compute="_compute_website_seo_returns",
        store=True,
        readonly=False,
    )
    website_seo_return_fees = fields.Selection(
        RETURN_FEES,
        string="Return shipping",
        compute="_compute_website_seo_returns",
        store=True,
        readonly=False,
    )
    website_seo_opening_hours_count = fields.Integer(
        string="Number of opening hours lines",
        compute="_compute_website_seo_opening_hours_count",
    )

    @api.depends("website_id")
    def _compute_website_seo_returns(self):
        for settings in self:
            for name, website_name in RETURN_FIELDS.items():
                settings[name] = settings.website_id[website_name]

    @api.depends("website_id.seo_opening_hours_ids")
    def _compute_website_seo_opening_hours_count(self):
        for settings in self:
            settings.website_seo_opening_hours_count = len(
                settings.website_id.seo_opening_hours_ids
            )

    def set_values(self):
        res = super().set_values()
        for settings in self.filtered("website_id"):
            website = settings.website_id
            values = {
                website_name: settings[name]
                for name, website_name in RETURN_FIELDS.items()
                if settings[name] != website[website_name]
            }
            if values:
                website.write(values)
        return res

    def action_website_seo_opening_hours(self):
        """R40: the opening hours of the website being configured."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "website_seo_structured_data.website_business_hours_action"
        )
        action["domain"] = [("website_id", "=", self.website_id.id)]
        action["context"] = {"default_website_id": self.website_id.id}
        action["name"] = self.env._(
            "Opening hours of %(website)s", website=self.website_id.name
        )
        return action
