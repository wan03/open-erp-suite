# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class RentalLegalChoice(models.Model):
    """R33: the log of the legal settings of rentals. Read-only, never
    deleted."""

    _name = "rental.legal.choice"
    _description = "Rental legal setting choice"
    _order = "chosen_at desc, id desc"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    setting = fields.Selection(
        [
            ("deposit", "Security deposits when collected"),
            ("late", "Late-return charges"),
            ("damage", "Damage charges"),
            ("loss", "Losses"),
            ("compensation_tax", "Tax for compensation"),
        ],
        required=True,
        readonly=True,
    )
    value = fields.Selection(
        [
            ("guarantee", "Refundable guarantee"),
            ("fiscal_document", "Collection backed by a fiscal document"),
            ("additional_rent", "Additional rent"),
            ("service", "Service"),
            ("sale_of_goods", "Sale of the item"),
            ("compensation", "Compensation"),
            ("tax", "A tax"),
            ("none", "None"),
        ],
        readonly=True,
    )
    tax_id = fields.Many2one("account.tax", readonly=True)
    user_id = fields.Many2one(
        "res.users", string="Chosen by", required=True, readonly=True
    )
    chosen_at = fields.Datetime(
        string="Chosen at",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    sources_text = fields.Text(string="Sources shown", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise UserError(
                self.env._("The decision history is written by the rental settings.")
            )
        return super().create(vals_list)

    def write(self, vals):
        if vals:
            raise UserError(self.env._("The decision history cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("The decision history cannot be deleted."))
