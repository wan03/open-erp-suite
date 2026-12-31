# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, fields, models


class RentalDepositAccountWizard(models.TransientModel):
    """R92: create the customer deposits account with the code the user
    gives (charts differ, so no code is guessed)."""

    _name = "rental.deposit.account.wizard"
    _description = "Create the customer deposits account"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    code = fields.Char(required=True)
    name = fields.Char(
        required=True,
        default=lambda self: self.env._("Customer security deposits"),
    )

    def action_confirm(self):
        self.ensure_one()
        account = (
            self.env["account.account"]
            .with_company(self.company_id)
            .create(
                {
                    "code": self.code,
                    "name": self.name,
                    "account_type": "liability_current",
                    "reconcile": True,
                    "company_ids": [Command.set(self.company_id.ids)],
                }
            )
        )
        self.company_id.sudo().rental_deposit_account_id = account
        return {"type": "ir.actions.client", "tag": "reload"}
