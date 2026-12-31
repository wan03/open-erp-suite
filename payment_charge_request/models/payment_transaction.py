# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    charge_request_id = fields.Many2one(
        "payment.charge.request",
        string="Charge",
        readonly=True,
        index="btree_not_null",
        ondelete="restrict",
    )
    charge_processed = fields.Boolean(readonly=True, copy=False)

    def _charge_counted(self):
        """The transactions whose amounts count on a charge: not validations,
        and not the source of partial captures (their children count)."""
        return self.filtered(
            lambda tx: tx.operation != "validation"
            and not tx.child_transaction_ids.filtered(
                lambda child, op=tx.operation: child.operation == op
            )
        )

    def _charge_method_name(self):
        """R71: the payment method's name, else the provider's."""
        self.ensure_one()
        tx = self.sudo()
        return tx.payment_method_id.name or tx.provider_id.name or ""

    def _charge_support_refund(self):
        """R81: as Community's refund wizard decides."""
        self.ensure_one()
        tx = self.sudo()
        provider_support = tx.provider_id.support_refund or "none"
        method = tx.payment_method_id
        method_support = (method.primary_payment_method_id or method).support_refund
        if provider_support == "none" or method_support == "none":
            return "none"
        if "full_only" in (provider_support, method_support):
            return "full_only"
        return "partial"

    def _create_child_transaction(
        self, amount, is_refund=False, **custom_create_values
    ):
        """Refunds and partial captures stay on the charge (R81)."""
        if self.charge_request_id:
            custom_create_values.setdefault(
                "charge_request_id", self.charge_request_id.id
            )
        return super()._create_child_transaction(
            amount, is_refund=is_refund, **custom_create_values
        )

    def _update_state(self, allowed_states, target_state, state_message):
        """R49, R71: messages of state changes other than `done`."""
        txs = super()._update_state(allowed_states, target_state, state_message)
        if target_state != "done":
            for charge in txs.charge_request_id:
                charge.sudo()._on_transaction_state(
                    txs.filtered(lambda tx, c=charge: tx.charge_request_id == c)
                )
        return txs

    def _post_process(self):
        """R49: after Community's post-processing, a done transaction updates
        its charge (once)."""
        res = super()._post_process()
        for tx in self.filtered(
            lambda t: t.charge_request_id
            and t.state == "done"
            and not t.charge_processed
        ):
            tx.sudo().charge_processed = True
            tx.charge_request_id.sudo()._on_transaction_done(tx.sudo())
        return res
