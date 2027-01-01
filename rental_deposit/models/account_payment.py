# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    rental_deposit_id = fields.Many2one(
        "rental.deposit",
        string="Security deposit",
        readonly=True,
        copy=False,
        index="btree_not_null",
        check_company=True,
    )
    # R98
    rental_deposit_receipt_seq = fields.Integer(readonly=True, copy=False)
    rental_deposit_receipt_number = fields.Char(
        string="Deposit receipt", readonly=True, copy=False
    )
    rental_deposit_receipt_attachment_id = fields.Many2one(
        "ir.attachment", string="Deposit receipt file", readonly=True, copy=False
    )

    _rental_deposit_receipt_uniq = models.Constraint(
        "UNIQUE(rental_deposit_id, rental_deposit_receipt_seq)",
        "Two receipts of a deposit cannot have the same number.",
    )

    def _prepare_move_line_default_vals(
        self, write_off_line_vals=None, force_balance=None
    ):
        """R92: the deposit's line of the payment carries the deposit."""
        lines = super()._prepare_move_line_default_vals(
            write_off_line_vals=write_off_line_vals, force_balance=force_balance
        )
        if self.rental_deposit_id:
            account = self.company_id.rental_deposit_account_id
            for vals in lines:
                if account and vals.get("account_id") == account.id:
                    vals["rental_deposit_id"] = self.rental_deposit_id.id
        return lines

    def _rental_deposit_receipt_method(self):
        self.ensure_one()
        return (
            self.payment_method_line_id.name
            or self.payment_transaction_id.provider_id.name
            or self.journal_id.name
        )
