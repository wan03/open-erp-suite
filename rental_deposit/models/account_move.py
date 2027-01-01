# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    rental_deposit_id = fields.Many2one(
        "rental.deposit",
        string="Security deposit",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    rental_deposit_role = fields.Selection(
        [
            ("invoice", "Deposit invoice"),
            ("decrease", "Credit note of a deposit decrease"),
            ("apply", "Deposit application"),
            ("settlement", "Deposit settlement credit note"),
            ("difference", "Settlement difference"),
        ],
        string="Role in the deposit",
        readonly=True,
        copy=False,
    )

    def action_view_rental_deposit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "rental.deposit",
            "view_mode": "form",
            "res_id": self.rental_deposit_id.id,
        }


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # R92: every item of the deposit account made by this module
    rental_deposit_id = fields.Many2one(
        "rental.deposit",
        string="Security deposit",
        readonly=True,
        index="btree_not_null",
    )
