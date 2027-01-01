# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    rental_deposit_account_id = fields.Many2one(
        related="company_id.rental_deposit_account_id", readonly=False
    )
    rental_deposit_mode_default = fields.Selection(
        related="company_id.rental_deposit_mode_default", readonly=False
    )
    rental_deposit_due_default = fields.Selection(
        related="company_id.rental_deposit_due_default", readonly=False
    )
    rental_deposit_product_id = fields.Many2one(
        related="company_id.rental_deposit_product_id", readonly=False
    )
    rental_deposit_apply_journal_id = fields.Many2one(
        related="company_id.rental_deposit_apply_journal_id", readonly=False
    )
    rental_deposit_difference_account_id = fields.Many2one(
        related="company_id.rental_deposit_difference_account_id", readonly=False
    )
    rental_deposit_send_request = fields.Boolean(
        related="company_id.rental_deposit_send_request", readonly=False
    )
    rental_deposit_send_receipt = fields.Boolean(
        related="company_id.rental_deposit_send_receipt", readonly=False
    )
    rental_deposit_send_settlement = fields.Boolean(
        related="company_id.rental_deposit_send_settlement", readonly=False
    )
    rental_deposit_settle_days = fields.Integer(
        related="company_id.rental_deposit_settle_days", readonly=False
    )

    def action_rental_deposit_create_account(self):
        """R92: "Create account"."""
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Create the customer deposits account"),
            "res_model": "rental.deposit.account.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_company_id": self.company_id.id},
        }
