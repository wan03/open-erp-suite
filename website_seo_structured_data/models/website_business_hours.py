# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

DAYS_OF_WEEK = [
    ("0", "Monday"),
    ("1", "Tuesday"),
    ("2", "Wednesday"),
    ("3", "Thursday"),
    ("4", "Friday"),
    ("5", "Saturday"),
    ("6", "Sunday"),
]


def float_to_hhmm(value):
    """Hours as a float (8.5) to HH:MM ("08:30"), rounded to the minute."""
    minutes = round(value * 60)
    return "{:02d}:{:02d}".format(*divmod(minutes, 60))


class WebsiteBusinessHours(models.Model):
    """One opening-hours line of a website's business (R40)."""

    _name = "website.business.hours"
    _description = "Business opening hours line"
    _order = "website_id, day_of_week, opens, sequence, id"

    website_id = fields.Many2one(
        "website",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env["website"].get_current_website(),
    )
    sequence = fields.Integer(default=10)
    day_of_week = fields.Selection(
        DAYS_OF_WEEK, string="Day of week", required=True, default="0"
    )
    opens = fields.Float(required=True)
    closes = fields.Float(required=True)

    # Community caches public pages (website.page, "templates" cache): drop the
    # cached pages when the hours change, as a write on `website` does.
    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self.env.registry.clear_cache("templates")
        return lines

    def write(self, vals):
        result = super().write(vals)
        self.env.registry.clear_cache("templates")
        return result

    def unlink(self):
        result = super().unlink()
        self.env.registry.clear_cache("templates")
        return result

    @api.constrains("opens", "closes")
    def _check_times(self):
        for line in self:
            if not (0.0 <= line.opens <= 24.0 and 0.0 <= line.closes <= 24.0):
                raise ValidationError(
                    self.env._("Opening hours must be between 00:00 and 24:00.")
                )
            if float_to_hhmm(line.opens) >= float_to_hhmm(line.closes):
                raise ValidationError(
                    self.env._("Closing time must be after opening time.")
                )
