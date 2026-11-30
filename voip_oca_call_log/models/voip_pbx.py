# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class VoipPbx(models.Model):
    _inherit = "voip.pbx"

    company_id = fields.Many2one(
        "res.company",
        help="Leave empty to let users of every company use this PBX.",
    )
    dial_format = fields.Selection(
        [
            ("e164_digits", "International, digits only"),
            ("e164", "International, with +"),
            ("local", "As dialled from the company's country"),
        ],
        default="e164_digits",
        required=True,
        help="How numbers are written in the requests sent to the PBX.",
    )
    outbound_prefix = fields.Char(
        help="Digits put in front of every external number, for example 9."
    )

    @api.constrains("outbound_prefix")
    def _check_outbound_prefix(self):
        for pbx in self:
            if pbx.outbound_prefix and not pbx.outbound_prefix.isdigit():
                raise ValidationError(
                    self.env._("The outbound prefix may contain digits only.")
                )

    @api.constrains("company_id")
    def _check_users_company(self):
        users = self.env["res.users"].search([("voip_pbx_id", "in", self.ids)])
        users._check_voip_pbx_company()
