# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    call_match_digits = fields.Integer(
        string="Digits to match",
        default=8,
        help="When a caller's number cannot be read in full, contacts are "
        "matched on this many final digits. 0 turns this off.",
    )

    @api.constrains("call_match_digits")
    def _check_call_match_digits(self):
        for company in self:
            value = company.call_match_digits
            if value != 0 and not 6 <= value <= 15:
                raise ValidationError(
                    self.env._("Digits to match must be 0, or between 6 and 15.")
                )
