# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

RETENTION_CHOICES = [
    ("10", "10 years"),
    ("custom", "Another period, under the rule your adviser names"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    fsm_worksheet_retention = fields.Selection(
        RETENTION_CHOICES,
        string="Minimum retention of worksheets",
    )
    fsm_worksheet_retention_years = fields.Integer(string="Retention Years")
    fsm_worksheet_retention_norm = fields.Char(
        string="Rule setting the retention period", size=200
    )
    fsm_photo_notice = fields.Text(
        string="Photo notice",
        translate=True,
        default=lambda self: self._default_fsm_photo_notice(),
    )

    def _default_fsm_photo_notice(self):
        return self.env._(
            "Photograph only the equipment and the work done. Keep people and "
            "personal documents out of the picture."
        )
