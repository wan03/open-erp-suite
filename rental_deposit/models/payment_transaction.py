# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    rental_deposit_id = fields.Many2one(
        "rental.deposit",
        string="Security deposit",
        readonly=True,
        index="btree_not_null",
    )

    @api.model
    def _compute_reference_prefix(self, separator, **values):
        """R94: the reference of a deposit transaction starts with the
        deposit's number."""
        deposit_id = values.get("rental_deposit_id")
        if deposit_id:
            deposit = self.env["rental.deposit"].sudo().browse(deposit_id).exists()
            if deposit:
                return deposit.name
        return super()._compute_reference_prefix(separator, **values)

    def _create_child_transaction(
        self, amount, is_refund=False, **custom_create_values
    ):
        """R104: a refund of a deposit transaction belongs to the deposit."""
        if self.rental_deposit_id and "rental_deposit_id" not in custom_create_values:
            custom_create_values["rental_deposit_id"] = self.rental_deposit_id.id
        return super()._create_child_transaction(
            amount, is_refund=is_refund, **custom_create_values
        )

    def _create_payment(self, **extra_create_values):
        """R95, R104: the payment of a deposit transaction is held on the
        deposit account (guarantee) and linked to the deposit."""
        deposit = self.rental_deposit_id.sudo()
        if not deposit:
            return super()._create_payment(**extra_create_values)
        extra_create_values["rental_deposit_id"] = deposit.id
        if deposit.tax_treatment != "fiscal_document":
            extra_create_values["destination_account_id"] = (
                deposit.company_id._rental_deposit_account().id
            )
        payment = super(
            PaymentTransaction, self.with_context(force_payment_move=True)
        )._create_payment(**extra_create_values)
        if payment.payment_type == "inbound":
            deposit._rental_deposit_on_payment(payment)
        else:
            deposit._rental_deposit_try_close()
        return payment

    def _log_message_on_linked_documents(self, message):
        res = super()._log_message_on_linked_documents(message)
        deposit = (self.source_transaction_id or self).rental_deposit_id
        if deposit:
            deposit.sudo().message_post(body=message)
        return res
